# DataPulse Profiler

Zero-dependency **Data Quality Profiler, Semantic Schema Inference Engine, Contract Validator & Population Stability Index (PSI) Drift Detector** written in pure Python stdlib.

## Usage

```bash
pip install -e ".[dev]"
datapulse profile dataset.csv --format markdown
datapulse validate dataset.csv contract.json
datapulse drift baseline.csv current.csv --cols price,quantity
```

## Capabilities

- Semantic type inference (`uuid`, `email`, `date`, `bool`, `int`, `float`, `string`).
- Summary quantiles (`min`, `p25`, `median`, `mean`, `p75`, `max`, `std`, IQR outlier count).
- Declarative JSON data-contract validation with CI-friendly exit codes.
- Distribution drift detection via **Population Stability Index (PSI)**.

## Testing

```bash
pytest -v
```

## License

MIT — see [LICENSE](LICENSE).
