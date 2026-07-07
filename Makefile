.PHONY: install test demo synth clean

install:
	pip install -r requirements.txt

test:
	pytest -q

demo:
	python -m deltatriage.cli demo

synth:
	python -m deltatriage.cli synth --out data/demo.csv

clean:
	rm -rf __pycache__ */__pycache__ .pytest_cache *.egg-info data/*.csv reports/*.html
