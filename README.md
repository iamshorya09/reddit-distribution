# Reddit Distribution

Find and review relevant Reddit discussions. Use Python 3.11+, run `python3 -m venv .venv`, `source .venv/bin/activate` and `pip install -r requirements.txt`. Copy `.env.example` to `.env` and supply credentials privately. Populate approved communities and exclusions in `config.yaml`, set an accurate disclosure and fill `brand_context.yaml` with approved facts. No communities are enabled by default. Run `python tools/run_pipeline.py --dry-run` first. External calls may incur charges. Review drafts and community rules before posting.
