# GitLab Report Validator

Standalone pytest + LLM validation framework for Markdown reports.

It validates reports against YAML-based semantic rules using an LLM judge.

## Installation

```bash
pip install -r requirements.txt
```
or
```bash
pip install -e ".[dev]"
```

## Configuration

Copy `.env.example` to `.env` and set the values:

| Variable | Description |
| --- | --- |
| `VALIDATOR_OUTPUT_FOLDER` | Reports root folder with generated `.md` reports (for example, `../dev_review/reports`) |
| `VALIDATOR_TEST_CASES_FOLDER` | Optional override path to an additional test cases folder |
| `VALIDATOR_LLM_API_KEY` | Judge LLM API key |
| `VALIDATOR_LLM_MODEL` | Judge model name |
| `VALIDATOR_LLM_API_BASE` | OpenAI-compatible API base URL |
| `VALIDATOR_LLM_TEMPERATURE` | Judge temperature (`0.0` recommended) |
| `VALIDATOR_LLM_TIMEOUT_SEC` | Judge request timeout |
| `VALIDATOR_LLM_MAX_TOKENS` | Judge max tokens |
| `VALIDATOR_PROMPT_PATH` | Path to LLM judge prompt template |

## Rule Sources

Rules are loaded from:

1. Built-in validator rules under `gitlab_report_validator/test_cases/`
2. Optional external rules via `--test-cases-dir` (or `VALIDATOR_TEST_CASES_FOLDER`)

Scope behavior:

- No scope (`global_rules.yaml`): applies to all reports
- folder named `QA`: applies to reports under `output/QA/`
- folder named `Ivanov.VS`: applies to reports whose relative output path contains `Ivanov.VS` or file names starts with `Ivanov.VS`

Rule files can be nested:
- If a rule file is in a guild folder (for example, `test_cases/QA/guild_rules.yaml`), guild scope is inferred from the folder name.
- If a rule file is in a user folder (for example, `test_cases/QA/Ivanov.VS/user_rules.yaml`), user scope is inferred from the folder name.

Recommended output layout:
- `reports/{guild}/{report_type}/{user}/*.md`
- `reports/{guild}/{report_type}/{user}_....md`

Important:
- `VALIDATOR_OUTPUT_FOLDER` must point to the reports root (for example, `reports/`, not `reports/Java/summary/`), otherwise guild scope matching may not apply as expected.

## YAML Schema

```yaml
guild: QA        # optional
user: Ivanov.VS # optional
rules:
  - id: jdbc-architecture
    criteria: >
      Использование JDBC вместо JPA не должно оцениваться как дефект.
    context: >
      JPA не подходит для обработки больших объемов данных.
    severity: error
```

Rule fields:

- `id` (required): unique rule identifier
- `criteria` (required): semantic acceptance criteria for the LLM judge
- `context` (optional): additional domain context
- `severity` (optional): `error` or `warning` (default: `error`)

## Run Validation

From `gitlab_report_validator/`:

```bash
# Default run: use .env and built-in test_cases/
pytest tests/ -v

# Override output root or external test cases if needed
pytest tests/ --output-dir=../dev_review/reports \
              --test-cases-dir=../some_utility/test_cases -v

# Show collected test cases without running
pytest tests/ --collect-only
```

Useful filters:

```bash
pytest tests/ -k "Java/summary/Petrov.VS_summary_202501_202602_good.md" --collect-only
pytest tests/ -k "QA" -v
pytest tests/ -k "summary" -v
pytest tests/ -k "Ivanov.VS" -v
pytest tests/ -k "jdbc-architecture" -v
```

## Notes

- Validation is semantic and LLM-based; there are no regex/string-only checks in this framework.
