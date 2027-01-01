package {{ cookiecutter.org_name_2 }}.{{ cookiecutter.package_name }}

import androidx.core.content.FileProvider

// The phone's camera puts the photo of a receipt straight into a folder of the app (see phone_photos.py). So the app needs
// no permission for the camera, and nothing lands in the gallery. Only that one folder can be written to, and only by the
// app that was asked (res/xml/nfh_photos.xml).
class PhotoPlace : FileProvider()
