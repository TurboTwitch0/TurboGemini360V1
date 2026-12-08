import asyncio
import importlib.util
import json
import sys
import types
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch


def module(name, **kwargs):
    mod = types.ModuleType(name)
    mod.__dict__.update(kwargs)
    sys.modules[name] = mod
    return mod


def local_url(value):
    parts = urlsplit(value)
    return types.SimpleNamespace(scheme=parts.scheme, host=parts.hostname, path=parts.path,
                                 userinfo=parts.username, query=parts.query, fragment=parts.fragment)


class Response:
    status_code = 200

    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data

    def raise_for_status(self):
        pass


class Model:
    def __init__(self, decisions, info):
        self.decisions = iter(decisions)
        self.info = info
        self.chats = []

    def __call__(self, **kw):
        assert kw['trust_env'] is False and kw['follow_redirects'] is False
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def post(self, path, json):
        if path == '/api/show':
            return Response(self.info)
        assert path == '/api/chat'
        assert json['model'] == 'qwen2.5vl:3b'
        assert json['stream'] is False and 'tools' not in json
        assert 'properties' in json['format'] or 'anyOf' in json['format']
        self.chats.append(json)
        return Response({'message': {'content': __import__('json').dumps(next(self.decisions))}})


def bootstrap():
    module('httpx', URL=local_url, AsyncClient=None, ConnectError=ConnectionRefusedError,
           TimeoutException=TimeoutError, HTTPStatusError=type('HTTPStatusError', (Exception,), {}))
    module('pyautogui', KEYBOARD_KEYS=['enter', 'ctrl', 'a'])
    class Monitor:
        def __enter__(self):
            self.monitors = [{}, dict(left=0, top=0, width=1920, height=1080)]
            return self
        def __exit__(self, *args):
            pass
    module('mss', mss=Monitor)
    module('examplepkg', __path__=[])
    module('examplepkg.gmail_sync', fetch_gmail_updates=lambda **kw: ['mail'])
    module('examplepkg.browser_context', get_browser_bookmarks=lambda **kw: ['bookmark'],
           get_browser_history=lambda **kw: ['history'])
    module('examplepkg.computer_use', capture_screen_base64=None,
           execute_desktop_action=None, get_screen_size=lambda: (1920, 1080))
    path = Path(__file__).resolve().parents[1] / 'src/turbogemini360/agent.py'
    spec = importlib.util.spec_from_file_location('examplepkg.agent', path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


agent = bootstrap()
finish = {'tool':'finish', 'answer':'Done'}
click = {'tool':'desktop_action','input':{'action':'click','x':500,'y':500},'expected':'The field contains the caret.'}
verified = {'status':'verified','evidence':'The caret is in the field.'}


async def scenario(decisions, *, allow=True, steps=6, info=None, frames=None, model='qwen2.5vl:3b', foreground=None):
    llm = Model(decisions, info if info is not None else {'capabilities': ['completion','vision']})
    frame_names = iter(frames if frames is not None else ['FRAME-alpha','FRAME-beta','FRAME-gamma','FRAME-delta'])
    foreground = iter(foreground) if foreground else None
    approvals = []
    events = []
    def capture():
        frame = next(frame_names)
        events.append(frame)
        return frame
    def dispatch(action, args):
        events.append(('input', action, args))
        return 'Dispatched'
    async def approve(action, args, expected):
        approvals.append((action, args, expected))
        return allow
    with patch.object(agent, 'os', types.SimpleNamespace(name='nt')), \
         patch.object(agent.httpx, 'AsyncClient', llm), patch.object(agent,'capture_screen_base64',capture), \
         patch.object(agent, 'execute_desktop_action', dispatch), patch.object(agent,'_foreground',lambda: next(foreground) if foreground else 11):
        result = await agent.run_local_agent('task', model=model, max_steps=steps, approve_action=None if allow is None else approve)
    assert 'FRAME-' not in json.dumps(result)
    for chat in llm.chats:
        assert len(chat['messages'][-1]['images']) == 1
        assert 'FRAME-' not in chat['messages'][-1]['content']
    return result, events, approvals, [q['messages'][-1]['images'][0] for q in llm.chats]


async def main():
    result, events, approvals, images = await scenario([click, verified, finish])
    assert result['answer'] == 'Done' and result['steps'][0]['verification']['status']=='verified', result
    assert events == ['FRAME-alpha', ('input','click',{'x':960,'y':540}),'FRAME-beta','FRAME-gamma']
    assert images == ['FRAME-alpha','FRAME-beta','FRAME-gamma'] and len(approvals) == 1
    result, _, _, images = await scenario([click, verified], steps=1)
    assert len(images)==2 and result['steps'][0]['verification']['status']=='verified'
    for allow in [False,None]:
        result, events, _, images = await scenario([click], allow=allow)
        assert events == images == ['FRAME-alpha']
        assert 'approved' in result['answer'].lower() or 'denied' in result['answer'].lower()
    for verdict in ['uncertain','failed']:
        result, events, _, images = await scenario([click,{'status':verdict,'evidence':'No clear evidence.'}])
        assert len(images)==2 and result['steps'][0]['verification']['status'] == verdict
    result, _, _, _ = await scenario([click, verified], frames=['FRAME-same','FRAME-same'])
    assert result['steps'][0]['verification']['status']=='uncertain'
    reads = [{'tool':'search_gmail_updates'},{'tool':'read_browser_history'},{'tool':'read_browser_bookmarks'}]
    result, events, approvals, images = await scenario([*reads, finish])
    assert result['answer']=='Done' and events==images and len(images)==4 and approvals==[]
    assert [s['result'][0] for s in result['steps']]==['mail','history','bookmark']
    for info in [{'capabilities':['completion']},{'capabilities':['vision'],'remote_host':'https://example.org'}]:
        result, events, _, images = await scenario([], info=info)
        assert not events and not images
    result, events, _, _ = await scenario([], model='gemma4:cloud')
    assert not events
    result, events, _, _ = await scenario([{'tool':'desktop_action','input':{'action':'click','x':1100,'y':0},'expected':'x'}])
    assert len(events) == 1 and not result['steps']
    result, events, _, _ = await scenario([click], foreground=[11,11,22])
    assert not any(isinstance(x,tuple) for x in events)
    for setting in ['https://example.org:11434', 'http://127.0.0.1/forward', 'http://user@localhost:11434']:
        with patch.object(agent,'OLLAMA_URL',setting):
            result, events, _, images = await scenario([])
            assert 'loopback' in result['answer'] and not events
    print('PASS: local image requests, coordinate mapping, execution order, final-step verification, denial/default, inconclusive/unchanged frames, context tools, remote/text models, invalid coordinates, focus change, loopback-only URLs.')


asyncio.run(main())
