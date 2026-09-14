.PHONY: test image acceptance

test:
	./scripts/test.sh

image:
	./scripts/build_image.sh puzzlegpu:portable portable

acceptance:
	./scripts/acceptance.sh

