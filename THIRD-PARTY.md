# Third-party software

The bundled layout engine is [BabelDOC 0.8.1](https://github.com/funstory-ai/BabelDOC/tree/v0.8.1) (AGPL-3.0). The build redirects its resource cache into the Zotero profile. The packaged dependency notices are under `runtime/vendor/*.dist-info`. [BabelDOC Assets](https://github.com/funstory-ai/BabelDOC-Assets) contains font and layout asset sources and metadata.

The local inference engine is [llama.cpp b13043](https://github.com/ggml-org/llama.cpp/tree/b13043) (MIT), with its original Windows CPU binaries. The first translation downloads [Tencent Hy-MT3-1.8B Q4_K_M](https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF) (Apache-2.0) and verifies the published SHA-256 before use. Translation requests use the local loopback interface by default. Optional terminology lookup sends candidate phrases to Wikipedia. Optional cloud translation and review route selected source passages through Cloudflare Workers to Alibaba Cloud Bailian. Both require explicit opt-in for each task.

The Python runtime uses the [official Windows embeddable CPython 3.13.11 distribution](https://www.python.org/downloads/release/python-31311/).

This add-on's source is included under AGPL-3.0-or-later in `bootstrap.js`, `view.js`, `runtime/academic.py`, `runtime/fetch_asset.py`, `runtime/translate.py`, `runtime/assistance.py`, `runtime/semantic_layout.py`, `runtime/alignment.py` and `runtime/document_formats.py`. Upstream source and notices are available from the projects linked above.

## Public distribution notices

- [Corresponding plugin source, build script, and BabelDOC local cache adjustment](https://github.com/When-zh/zotero-paper-offline-zh/tree/v3.0.3) are supplied under AGPL-3.0-or-later. See the source archive on the release page for the matching snapshot.
- [BabelDOC 0.8.1 source distribution](https://pypi.org/project/BabelDOC/0.8.1/#files) and [PyMuPDF 1.26.7 source distribution](https://pypi.org/project/PyMuPDF/1.26.7/#files) are available under AGPL-3.0. Its embedded MuPDF source is [MuPDF 1.26.12](https://mupdf.com/releases/archive/mupdf-1.26.12-source.tar.gz). The package preserves the upstream license files and metadata.
- The font notices, SIL OFL 1.1 text, NAVER Maru Buri redistribution notice, and llama.cpp MIT license accompany the installer in `licenses/`. [Go Noto Universal](https://github.com/satbyy/go-noto-universal#license) distributes the generated fonts under OFL 1.1.
- The [ONNX layout model](https://huggingface.co/wybxc/DocLayout-YOLO-DocStructBench-onnx) is identified by its SHA-256 in the runtime inventory. The model publisher declares Apache-2.0. The [DocLayout-YOLO source implementation](https://github.com/opendatalab/DocLayout-YOLO) is AGPL-3.0.
