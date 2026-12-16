import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel

from parser import LawLink, detect

app = FastAPI(title="Law Links Service")


class TextRequest(BaseModel):
    text: str


class LinksResponse(BaseModel):
    links: list[LawLink]


@app.post("/detect")
def get_law_links(data: TextRequest) -> LinksResponse:
    """Вернуть отдельный объект для каждой указанной нормы."""
    return LinksResponse(links=detect(data.text))


@app.get("/health")
def health_check():
    return {"status": "healthy"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8978)
