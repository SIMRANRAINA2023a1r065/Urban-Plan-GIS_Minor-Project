from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

app = FastAPI(title="Urban layers")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_DIR = Path(__file__).resolve().parent / "data"


@app.get("/")
def root():
    return {
        "status": "ok",
        "service": "Urban layers",
        "endpoints": ["/api/layers", "/api/layers/{name}", "/docs"],
        "layers": list_layers(),
    }


@app.get("/api/layers")
def list_layers():
    return sorted(p.stem for p in DATA_DIR.glob("*.geojson"))


@app.get("/api/layers/{name}")
def get_layer(name: str):
    path = DATA_DIR / f"{name}.geojson"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Layer not found")
    return FileResponse(path, media_type="application/json")