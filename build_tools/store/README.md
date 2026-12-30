What Google Play shows about the app. The workflow "Publish on Google Play" sends it.

- `title.txt` (30 letters at most; not there: the title stays as it is), `short_description.txt` (80), `description.txt` (4000)
- `whats_new.txt` (500): what is new in the next version
- `phone/`, `tablet7/`, `tablet10/`: 2 to 8 pictures each, in the order of their names
- `feature.jpg`: the wide picture, 1024 x 500
- `icon.png`: the sign of the app in the store, 512 x 512 (made by `build_tools/logo/make_logo.py`, like every picture with the logo)
- `google_project.txt`: the number and the name of the Google project made by `google_play_setup.sh` (not a secret)
