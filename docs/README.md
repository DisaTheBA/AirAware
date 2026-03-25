# Plant Classifier and Allergy Consultant (Terminal Prototype)

Plant image classification and allergy guidance. Uses a single multimodal LLM (Azure OpenAI).

## Setup

```bash
cd Project/AirAware
pip install -r requirements.txt
```

Copy `.env` from `AI/Day9/` or create one from `.env.example`. The script loads `.env` from this folder, `Project/`, or current directory.

## Usage

Run interactively. Type `quit` or `q` to exit.

```bash
python plant_analysis.py
```

Single prompt. Examples:
- `flower.jpg` – identify plant (default question)
- `flower.jpg could this cause allergies?` – image + allergy question → text response, ends with "Did this plant cause symptoms for you?"
- `yes I'm sneezing` – (after above) user reports symptoms → saves to `allergies/`, LLM responds "Memory updated" + normal message
- `do I have any allergies?` – calls `get_allergy_records`, reads saved data, summarizes allergies
- `flower.jpg could this plant cause problems for me?` – identifies plant + checks records against saved allergies
- `what are spring allergens?` – text-only

## Env vars

- `FOUNDRY_EMBEDDINGS_ENDPOINT` / `FOUNDRY_EMBEDDINGS_KEY` – Azure OpenAI (same as Day9)
- `AZURE_VISION_DEPLOYMENT` or `AZURE_OPENAI_DEPLOYMENT` – vision model (default: gpt-4o)
