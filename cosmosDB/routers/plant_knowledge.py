from fastapi import APIRouter, HTTPException
from azure.core.exceptions import AzureError

from models import (
    PlantSearchRequest,
    PlantSearchResponse,
    PlantSearchResult,
    PlantKnowledgeCreate,
    PlantKnowledgeResponse,
    PlantKnowledgeErrorResponse,
)
from database import search_client, plant_knowledge_container

router = APIRouter(prefix="/plant-knowledge", tags=["plant-knowledge"])


@router.post("/search", response_model=PlantSearchResponse)
async def search_plant_knowledge(body: PlantSearchRequest):
    """
    Search plant allergy knowledge via Azure AI Search.

    Returns matching plants with allergy info using keyword search against
    the plantknowledgerag index.
    """
    try:
        results = search_client.search(
            search_text=body.query,
            select=["id", "chunk", "allergy_relevance", "peak_season", "symptoms"],
            top=body.top_k,
        )

        seen_ids: set[str] = set()
        plants: list[PlantSearchResult] = []

        for result in results:
            doc_id = result.get("id")
            if doc_id and doc_id not in seen_ids:
                seen_ids.add(doc_id)
                plants.append(
                    PlantSearchResult(
                        plant_identification=result.get("chunk", ""),
                        allergy_relevance=result.get("allergy_relevance"),
                        peak_season=result.get("peak_season"),
                        symptoms=result.get("symptoms"),
                    )
                )

        return PlantSearchResponse(results=plants)

    except AzureError as e:
        raise HTTPException(status_code=500, detail=f"Search error: {str(e)}")


@router.post(
    "",
    response_model=PlantKnowledgeResponse,
    responses={400: {"model": PlantKnowledgeErrorResponse}},
)
async def add_plant_knowledge(body: PlantKnowledgeCreate):
    """
    Add or upsert a plant document in Cosmos DB plant_knowledge container.

    Used when the chatbot's LLM generates info for a plant not in the index.
    After upsert, the indexer will sync to Azure AI Search (may be delayed).
    """
    if not body.id:
        raise HTTPException(
            status_code=400,
            detail={"status": "error", "message": "Document has no id"},
        )

    try:
        doc = {
            "id": body.id,
            "plant_identification": body.plant_identification,
            "allergy_relevance": body.allergy_relevance,
            "peak_season": body.peak_season,
            "symptoms": body.symptoms or "",
        }
        plant_knowledge_container.upsert_item(doc)

        return PlantKnowledgeResponse(status="ok", id=body.id)

    except AzureError as e:
        raise HTTPException(
            status_code=500,
            detail={"status": "error", "message": str(e)},
        )
