# Build Miai Riichi Viewer on Linux

The desktop app runs a local server and uses [Mikiri](https://github.com/nanomena/mikiri) for inference and game events. You can build and test both projects without model weights.

## Build and test

Use Python 3.12, Node.js 22, CMake 3.16 or later, a C++17 compiler and Xvfb.
Start in the Viewer repository. CMake expects the Mikiri source in a sibling directory named `mikiri`.

```sh
git clone --branch v2612 https://github.com/nanomena/mikiri.git ../mikiri
```

Run the following commands from the Viewer directory.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --target viewer_native
cmake --install build --prefix .
python -m pytest -q miai/riichi/tests
npm ci
python scripts/riichi_table_sounds.py
npm run build
node node_modules/electron/install.js
ELECTRON="$PWD/node_modules/electron/dist/electron" PYTHONPATH="$PWD" xvfb-run -a node --test --test-concurrency=1 miai/riichi/local/tests/*.test.mjs
```

The tests exercise local play, resume, editing, review, simulation and take-over with constructed model outputs. They use the native rule and projection libraries. The tests run without an account or a message broker.

## Running with models

Use a separate data directory for game records, settings, logs and models. Obtain the three-player model, the standard four-player model and the separate four-player H model from the distributor, together with their SHA-256 digests and the model release label (for example, `2612`). Use the filenames listed in [the model configuration](miai/deploy.toml). With those values set in the shell, run the installation command once for a new data directory.

```sh
python -m miai.riichi.local.packages --data "$DATA" --source "$MODELS" \
  --sha256-3p "$SHA3" --sha256-4p "$SHA4" --sha256-4h "$SHA4H" --version "$RELEASE"
npm start -- --python="$(command -v python)" --data="$DATA" --port=8030
```

For later starts repeat only the last command with the same data directory and port.

## Portable builds

The same Electron entry point starts both builds. In a portable build, place the installed `models/` directory under `resources/app/` next to `miai/`, and the Python environment under `resources/python/`. Keep the generated frontend in `miai/riichi/frontend/dist/`. The app reads the bundled models directly. Game records, settings and logs stay in the user data directory across upgrades. No source patch is needed.

## Source layout

- `riichi_runtime/` contains the game, rule tables and memory-backed seats. See `riichi_runtime/mahjax/NOTICE` and the accompanying license and source manifest.
- `miai/riichi/local/` owns the desktop process and the local HTTP server.
- `miai/riichi/frontend/` and `miai/ui/` contain the page and its shared components. Font and tile attributions accompany those files.
- `runtime.lock` and `viewer.revision` identify the source snapshots. Each is the first 40 hexadecimal digits of a SHA-256 digest of file paths and contents.

The shared page routes live in `miai/riichi/frontend/src/ViewerApp.tsx`. Hosts supply their own entry pages. The room, analysis and recorded game endpoints are installed from `room_routes.py`, `analysis_routes.py` and `review_logs.py`. A host supplies its link reader when installing analysis routes.
