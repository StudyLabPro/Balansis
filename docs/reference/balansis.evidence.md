# balansis.evidence

[Source](../../balansis/evidence.py) · [Reference index](index.md)

```python
class EvidenceBalance(TypedDict):
    positive: int

    negative: int

    total: int

    balance: float | None

    status: Literal['empty', 'balanced', 'positive', 'negative']
```

```python
def evidence_balance(positive: int, negative: int) -> EvidenceBalance:
    ...
```
