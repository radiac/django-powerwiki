.PHONY: codemirror

CODEMIRROR_BUILD := npm install --silent \
	&& node_modules/.bin/esbuild codemirror.js \
	   --bundle --format=esm --minify --outfile=build/codemirror.js

codemirror:
	docker run --rm \
		-v "$(CURDIR)/vendor:/vendor" \
		-w /vendor \
		node:alpine \
		sh -c "$(CODEMIRROR_BUILD)"
	cp vendor/build/codemirror.js django_powerwiki/static/powerwiki/codemirror.js
