# ARENA1 HD wall banners (Workshop 3861600403)

Original site vector: deploy/pages-preview/site/assets/arena1-unified/brand-dark-v1.svg at 689ca0c. Colors #101010, #F5F4F1, #FF785F. All original 38 ad-material names and nonsolid flags preserved; lossless 2048px TGA textures and no map-lighting/animated overlay tint on ad surfaces. Original package in parent commit.

Build using Python with Pillow + PyMuPDF on Mac: put the source SVG in a scratch directory as brand.svg; run build.py <scratch-dir> <old-pk3>. Preview file is a design proof, not an in-game screenshot. Publish only to existing Workshop item, validate checksum, client downloads and sv_pure then deploy to both servers when empty.
