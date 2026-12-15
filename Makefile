.PHONY: build diagrams validate clean

build:
	zola build

diagrams:
	python3 tools/render_diagrams.py

validate: build
	python3 tools/validate.py

clean:
	rm -rf public
