from setuptools import setup
from setuptools.command.bdist_wheel import bdist_wheel
from pathlib import Path


class NativeWheel(bdist_wheel):
    def finalize_options(self):
        super().finalize_options()
        self.root_is_pure = False

    def get_tag(self):
        return "py3", "none", super().get_tag()[2]


if not Path("skycrawler/bin/skycrawler").is_file():
    raise RuntimeError("Run the repository build script to stage the native executable")
setup(cmdclass={"bdist_wheel": NativeWheel})
