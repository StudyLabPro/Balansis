# Examples

From the repository root, install the project with `python -m pip install -e .`,
then run `python examples/01_numerics.py`. For Jupyter, install
`python -m pip install -e '.[notebook]'` and open the matching notebook.
Every example prints its result and checks the numerical behavior with assertions.

Start with **01_numerics**: compare an explicit left fold, the current Python
`sum`, `math.fsum`, NumPy and Balansis. Python 3.12 improved float summation;
recovering `1.0` from `[1e16, 1.0, -1e16]` is not unique to Balansis. The dot-product
example explains the more specific contract: preserve product residuals until
the final rounding. It also runs `math.sumprod` where available.

- [01_numerics.py](01_numerics.py) · [Notebook](01_numerics.ipynb)
- [02_linear_algebra.py](02_linear_algebra.py) · [Notebook](02_linear_algebra.ipynb)
- [03_algebra.py](03_algebra.py) · [Notebook](03_algebra.ipynb)
- [05_finance.py](05_finance.py) · [Notebook](05_finance.ipynb)
- [06_streams.py](06_streams.py) · [Notebook](06_streams.ipynb)

The remaining examples demonstrate reconstruction checks, finite-field algebra,
decimal ledger balances, and bounded consumption of streams. They are API
examples, not evidence of a general accuracy or speed advantage. Run the complete
scripts, notebooks and guide snippets with `python scripts/validate_examples.py`.
