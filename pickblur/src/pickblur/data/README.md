# Bundled data

`haarcascade_frontalface_default.xml` is redistributed unmodified from the
[OpenCV](https://github.com/opencv/opencv) project
(`data/haarcascades/haarcascade_frontalface_default.xml`), licensed under
the Intel License Agreement / BSD-3-Clause terms included at the top of
the XML file itself. It is bundled here so that `pickblur`'s face
detection works out of the box without depending on the installed
`opencv-python` wheel also shipping its own copy of OpenCV's cascade data.
