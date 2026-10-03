.PHONY: setup dev simulate trigger-spike test benchmark benchmark-ingestion benchmark-detection benchmark-video

PYTHON ?= python
STREAM_ID ?= arena-finals
OUT ?= .runtime/benchmarks

setup:
	$(PYTHON) -m pip install -e ".[dev,aws,bench]"
	cd apps/frontend && npm ci
	cd infrastructure && npm ci

dev:
	docker compose up --build

simulate:
	$(PYTHON) -m peakclip.server --auto-spike

trigger-spike:
	$(PYTHON) -m peakclip.trigger --stream $(STREAM_ID)

test:
	$(PYTHON) -m pytest
	$(PYTHON) -m ruff check
	cd apps/frontend && npm test && npm run build

benchmark: benchmark-detection benchmark-video
	$(PYTHON) -m benchmarks.run --out $(OUT)/local-rate.json local-rate --wire

benchmark-ingestion:
	$(PYTHON) -m benchmarks.run --out $(OUT)/ingestion.json ingestion --stream "$(KINESIS_STREAM)" --stream-id "$(STREAM_ID)" $(AWS_RUN)

benchmark-detection:
	$(PYTHON) -m benchmarks.run --out $(OUT)/detection.json detection

benchmark-video:
	$(PYTHON) -m benchmarks.run --out $(OUT)/video.json video
