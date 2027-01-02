# Third-party resources

## Included files

- [Universal Category System](https://universalcategorysystem.com/) v8.2.1 by Tim Nielsen, Justin Drury, Kai Paquin and contributors. [CSV source](https://github.com/jmrsound/ucs-tools/blob/main/src/ucs_tools/data/ucs_v8.2.1.csv). Sori Depot uses a local Korean label mapping alongside the taxonomy.
- [Pretendard](https://github.com/orioncactus/pretendard) font under the [SIL Open Font License](assets/Pretendard-LICENSE.txt).
- [Lucide](https://lucide.dev/) SVG icons embedded in the player. See the [license notices](assets/Lucide-LICENSE.txt).

## Optional downloads

Model weights are downloaded separately. See [the manifest](assets/models.json) for specific URLs, lengths and SHA-256 hashes. Consult the respective model cards and upstream terms before redistribution.

| Use | Upstream | Runtime files |
| --- | --- | --- |
| Audio events | [Google YAMNet](https://github.com/tensorflow/models/tree/master/research/audioset/yamnet) | [ONNX conversion](https://huggingface.co/zeropointnine/yamnet-onnx) |
| Audio and text embeddings | [LAION CLAP](https://huggingface.co/laion/clap-htsat-unfused) | [Xenova ONNX](https://huggingface.co/Xenova/clap-htsat-unfused) |
| Korean to English | [Helsinki-NLP OPUS-MT](https://huggingface.co/Helsinki-NLP/opus-mt-tc-big-ko-en) | [CTranslate2 conversion](https://huggingface.co/eskara1398/opus-mt-tc-big-ko-en-ct2) |

## Optional online services

Used only through the `web` and `generate` commands. No audio from these services is included in this repository. Each downloaded or generated file is listed with its source in the library's `tracklist.csv`.

- [Openverse API](https://docs.openverse.org/terms_of_service.html) for finding [Freesound](https://freesound.org/) recordings under CC0, or CC BY when requested.
- [ElevenLabs](https://elevenlabs.io/creative-terms) for sound generation with the user's own key.

[Python packages](requirements.txt) and optional [FFmpeg](https://ffmpeg.org/) are installed separately and retain their own licenses.
