# The app online, for iPhones

The same program as the Android app, running inside the browser (Python as WebAssembly, drawn by Flutter). Nothing of it runs on a
server: the website only hands out files, and what people write down stays in their browser.

- `build_site.py OUT` puts the website together. It is published in the repository of the website, in the folder `hub`.
- `index.html`, `hub.js`: the front door. Loads the files once, keeps them on the phone, brings a new version beside the running
  one (it is there the next time), and shows how to put the app on an iPhone's Home Screen.
- `sw.js`: hands out the kept files, also without internet.
- `sounds/`: the sounds of the draw for browsers that don't know .ogg.
- `../../in_browser.py`: what Python can't do in a browser (threads, lines to the internet), done another way.

After a change of the app: build, copy the result to `hub` in the website, commit there.
