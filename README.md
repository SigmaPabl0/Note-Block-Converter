# Note Block Converter

Turn any song (mp3/wav) into a working **Minecraft Java Edition** note block build: a `.litematic` schematic with redstone, plus `.mid` and `.nbs` files.

> **Beta.** It works and has been used to build real songs in the game, but it has had limited testing. Expect rough edges (see [Known issues](#known-issues)).

## What is it for?

Existing tools (for example Note Block Studio) need a ready-made MIDI/NBS file and do not give you a build you can paste into the world. This program starts from an ordinary audio file and goes all the way to a redstone construction that plays the song. In the button (snake) mode you stand in one spot and every floor plays to you; in the minecart mode you ride along the build while it plays.

- Input: an audio file (mp3, wav, ...).
- Output: a schematic for [Litematica](https://github.com/maruohon/litematica), a map of the build (`map.html`), a report, and `.mid` / `.nbs` files for listening or editing elsewhere.
- All instruments of Java Edition are supported, including the copper-block instruments (trumpet, horn, trombone, tuba) added in 26.1.

## How it works

1. **Separation.** [Demucs](https://github.com/facebookresearch/demucs) splits the song into stems (bass, drums, guitar, piano, other, vocals).
2. **Transcription.** [Basic Pitch](https://github.com/spotify/basic-pitch) finds the notes of each stem; drum hits are detected with librosa and split into kick / snare / hi-hat.
3. **Cleanup and quantization.** Quiet and very short notes are removed, polyphony is limited, notes are snapped to the 10 ticks/second redstone grid, and the time stretch is chosen automatically.
4. **Instruments.** Every note gets an instrument and an octave based on its stem, pitch, duration and role. You can allow or forbid instruments with checkboxes, or choose any instruments per Demucs stem.
5. **Build.** The notes are placed on redstone "lanes" (floors) stacked so that they all play around the same spot; louder sounds are put on lanes closer to the listener, quieter ones farther away. A built-in mini simulator checks that every note block fires exactly once at the right tick.
6. **Starting the song.** Either by a **button** (snake layout), or by a **minecart** that rides along the build (three layouts: track above, between, or below the lanes). The powered rails of the minecart track are placed automatically by a small minecart physics model.

The program has a graphical window (no console), genre profiles (classic, chiptune, pop, rap, electro, ambient, light, **maximum**) and automatic profile detection.

## Requirements

- Minecraft **Java Edition** (tested with 26.2) and the **Litematica** mod to paste the schematic. Bedrock is not supported.
- **Windows 11** is the main platform. Linux (Debian/Ubuntu-like) has a build as well but is much less tested.
- Python **3.11**.
- An NVIDIA GPU is recommended for the separation step (RTX 20/30/40/50 series should work); without one it runs on the CPU, only slower.
- About 5–6 GB of disk space for PyTorch, Demucs and the other components.
- Internet on the first run (components and the Demucs model weights are downloaded, about 50 MB for the model).

## Installation

**Windows:** run `nbconv_Setup.exe` (no administrator rights needed). It installs the program, offers to install the components, and creates a desktop shortcut. The installer is not code-signed, so Windows SmartScreen may show a warning.

**Linux:** run `bash nbconv_linux_Setup.sh` (installs to `~/.local/share/nbconv`, no root), or unpack the `.tar.gz` and follow `README_LINUX.md`. The program opens in your browser.

**From source:** run `setup_windows.bat` / `setup_linux.sh` to create the virtual environments, then `start.bat` / `start.sh`.

## Usage

1. Start the program and drop in an audio file.
2. Pick a genre profile (or leave *auto*) and a build mode.
3. Press **Recognize and build**. It can take from a few minutes to much longer for long songs, depending on your hardware.
4. Take the `.litematic` from the `out/<track>/` folder (or from the folders set in *File copies*) and paste it with Litematica. Check `map.html` for a top view of the build.

## Known issues

- **Neural-network separation is not perfect.** Demucs sometimes leaks one instrument into another stem, and Basic Pitch can miss notes, add false ones, or get the octave wrong. The result is a recognisable melody, not a note-perfect copy. Try different profiles and the "fast notes" and vocal options; music with a clear melody and little noise (chiptune, classic, piano) works best.
- **Redstone grid is 10 ticks per second.** Very fast passages are quantized and may sound different from the original. Floating tempo (BPM changes) is not handled yet.
- **Limited testing.** Only a handful of songs have been built and listened to in the game. The minecart layout in particular depends on the game's physics: if the minecart drifts away from the sound, tune the two minecart settings (speed correction, offset behind the sound) in the window.
- **Big builds.** A long song with many floors can be huge (thousands of note blocks and repeaters). Tall builds with 10–11 floors may make the quietest low notes hard to hear from the farthest floors.
- **The interface window may break.** On some Windows PCs the WebView2 window occasionally turns black/white or freezes. The program notices this after about 13 seconds and **restarts itself** (up to 3 times, falling back to an Edge window). If it keeps happening, install/repair the Evergreen WebView2 Runtime and attach `app.log` to a bug report.
- **GPU support.** NVIDIA RTX 50xx cards are handled by installing a newer PyTorch (2.7 + CUDA 12.8); this path is new and has less testing. If the GPU does not work, the program falls back to the CPU.
- **Only one task at a time.** Closing the window (or browser tab on Linux) cancels the running task.
- **Linux** installation of the components and GPU use have not been verified on real systems. The `.nbs` export has no copper instruments (substitutes with the same range are used for preview).
- The first run needs to download model weights; there is no progress bar for this, so it can look like it hangs.

## Planned

- Polyline layout: looped layout for repeat, minecart sections of different length.
- Tempo map for songs with floating BPM.
- Download progress for model weights; localized installer messages.

## Feedback and bug reports

This is a beta: bug reports and test results are very welcome. Please open an **Issue** in the [Issues](https://github.com/SigmaPabl0/Note-Block-Converter/issues) tab of this repository. When reporting a problem, please attach `app.log` and the contents of the track's `out/<track>/` report files, and mention your OS, GPU and Minecraft version.

If you like the project, you can support it: <https://boosty.to/sigmapabl0/donate>

## Credits

[Demucs](https://github.com/facebookresearch/demucs), [Basic Pitch](https://github.com/spotify/basic-pitch), [librosa](https://librosa.org/), [litemapy](https://github.com/SmylerMC/litemapy), [pywebview](https://pywebview.flowrl.com/), [Litematica](https://github.com/maruohon/litematica). Minecraft is a trademark of Mojang AB; this project is not affiliated with Mojang or Microsoft.

## License

Released under the **GNU GPL v3.0** (see `LICENSE`). The program uses [litemapy](https://github.com/SmylerMC/litemapy), which is GPL-3.0, to write `.litematic` files. The other components (Demucs, Basic Pitch, PyTorch, librosa, pywebview) are installed separately by the setup script and keep their own licenses; none of them is bundled in this repository.

## Legal notes

- The repository contains no music, no Minecraft assets and no model weights. Models and libraries are downloaded from their official sources during setup.
- Converting a song is your own responsibility: songs are usually copyrighted, so check the rights before publishing or distributing schematics, `.mid`/`.nbs` files or videos made from someone else's music.
- Minecraft is a trademark of Mojang AB. This is an unofficial fan tool, not affiliated with or endorsed by Mojang or Microsoft.
