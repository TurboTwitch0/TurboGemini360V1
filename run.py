import uvicorn

if __name__ == "__main__":
    uvicorn.run("src.turbogemini360.server:app", host="127.0.0.1", port=3600, reload=True)
