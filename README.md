# A7 III (ILCE-7M3, fw 4.04) experimentation kit

This is my repository containing work outlining:
- reverse-engineered documentation of av-cam.bin, vcd-firmware.bin and numerous other .cpp locations in the 4.04 firmware binary
- scripts to create .mod files to add to the a7iii mod-loader (see [prism-research](https://github.com/AlphaPrism-dev/prism-research) for better info on the mod stuff)

I didn't include any of my actual decompilation work in the repo; I don't want a copyright strike. This is solely documentation found utilizing firmware downloaded from Sony themselves (particularly the macOS version)

The MLV2.TAR script is in another folder in my ssd and I'll probably remember to add it in to this repo, that modified script from [pogi's repo](https://github.com/abetllacer/a7iii-mods-private) will support my new mods. Most of them are for testing and I'm not going to stop you from trying to use them, but they (for the most part) will do nothing for you. The 3264x2160 mod is included as (I think) Stage 2B, but as everything is still in a testing stage I wouldn't recommend using any of these scripts outside of further work for the a7iii platform until it's more streamlined and I'm sure of the stability of it all. I don't claim any responsibility for those who break their cameras running these scripts.

### Table of Contents

- `/docs` this folder holds some overall docs of the project so far
- `/linux` linux scripts, i've been writing all my new ones here
- `/macos` older macos scripts, you can run any scripts in /linux on a mac anyways
- `/windows` older windows based scripts as well as the original camera_private folder output, and tools the scripts all run on. even if you aren't running it on windows, you need this folder
- `/research` this is the rest of my research. i've been writing basically everything over the last 2 weeks probably longer into `/research/deep_analysis`. in there you'll find the .c files for mod scripts to build, more decompilation work and in the FINDINGS.md file it shows basically everything i've done since moving to that folder.
- `/pack` custom wip version of [pogi's](https://github.com/abetllacer/a7iii-mods-private) and [prism's](https://github.com/AlphaPrism-dev/prism-research) modpack. the built mlv2.tar i honestly wouldn't recommend flashing, it just has a ton of my own work in progress mods and basically nothing actually usable. no open-gate, old 4:2:2 mod, if you want actual functionality check out [pogi's repo](https://github.com/abetllacer/a7iii-mods-private), he's the goat

### Python .venv quicksetup

I want to make sure this is mentioned lol

`establish a new virtual environment`
python3 -m venv .venv

`activate it`
source .venv/bin/activate

`install the packages`
python -m pip install capstone pyelftools unicorn ziglang

that should be all you need, just make sure to run everything in the virtual environment so the scripts can run without error

### Credits 

- The original creator that started my research so far [a7iii-open-gate-test](https://github.com/ArcaneLantern/a7iii-open-gate-test)
- prism-research and everyone over collaborating with BIONZ-X chipset work [here](https://github.com/AlphaPrism-dev/prism-research)
- pogi for further work with the mod-loader and other plugins [here](https://github.com/abetllacer/a7iii-mods-private)
