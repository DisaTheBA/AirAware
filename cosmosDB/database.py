from azure.cosmos import CosmosClient
from azure.search.documents import SearchClient
from azure.core.credentials import AzureKeyCredential
from config import (
    COSMOS_URI,
    COSMOS_KEY,
    COSMOS_DB_NAME,
    AZURE_SEARCH_ENDPOINT,
    AZURE_SEARCH_KEY,
    AZURE_SEARCH_INDEX,
)

client = CosmosClient(COSMOS_URI, COSMOS_KEY)
db = client.get_database_client(COSMOS_DB_NAME)

users_container = db.get_container_client("users")
sessions_container = db.get_container_client("sessions")
conditions_container = db.get_container_client("conditions")
plant_knowledge_container = db.get_container_client("plant_knowledge")
game_scores_container = db.get_container_client("game_scores")

search_client = SearchClient(
    endpoint=AZURE_SEARCH_ENDPOINT,
    index_name=AZURE_SEARCH_INDEX,
    credential=AzureKeyCredential(AZURE_SEARCH_KEY),
)
