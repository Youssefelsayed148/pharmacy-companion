from fastapi import FastAPI

app = FastAPI(title="Pharmacy Companion")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
