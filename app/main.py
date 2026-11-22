from fastapi import FastAPI

app= FastAPI(
    title = "PocketLedger",
    description = "A simulated wallet and transaction management API",
    version = "1.0.0"
)


@app.get("/health")
def health_check():
    return {"status": "ok"}
