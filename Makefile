.PHONY: build content diagrams pdf validate clean

build: content diagrams pdf
	zola build

content:
	python3 tools/convert.py all --write

diagrams: content
	python3 tools/render_diagrams.py

pdf:
	python3 tools/render_public_pdf.py

validate: build
	python3 tools/validate.py

clean:
	rm -rf \
		content/preface \
		content/epilogue \
		content/sets \
		content/vector-spaces \
		content/multilinear-algebra \
		content/linear-algebra-without-division \
		content/linear-algebra-over-r-and-c \
		diagrams \
		static/diagrams \
		static/downloads \
		public
