#!/usr/bin/env python3

# Important: import panda3d as the very first library - otherwise it crashes
import panda3d.core  # noqa

import sys
import argparse

from scripts.common import get_ini_conf, write_ini_conf  # noqa
from scripts.setup import make_output_dir, run_cmake, run_cmake_build

if __name__ == "__main__":

    # Arguments
    parser = argparse.ArgumentParser(description="P3DModuleBuilder")
    parser.add_argument(
        '--optimize', type=int, default=None,
        help="Optimize level, should match the one used for the Panda3D build",)
    parser.add_argument(
        "--clean", action="store_true", help="Forces a clean rebuild")
    parser.add_argument(
        "--cmake", type=str, default='cmake',
        help="Path to the version of CMake to use")
    parser.add_argument(
        '--macosx-sdk', type=str, default=None,
        help="MacOS-X SDK to use, should match the one used for the Panda3D build",)
    parser.add_argument(
        '--windows-sdk', type=str, default=None,
        help="Windows-X SDK to use",)
    parser.add_argument(
        '--cmake-generator', type=str, default=None,
        help="Windows: CMake generator to use, defaults to the Visual Studio used to build Panda3D",)
    parser.add_argument(
        '--python-libdir', type=str, default=None,
        help="Deprecated",)
    parser.add_argument(
        '--python-incdir', type=str, default=None,
        help="Path to the Python include files",)
    parser.add_argument(
        '--use-sdk-path', action="store_true",
        help="MacOS: Use the installed SDK path for the linked libraries",)
    parser.add_argument(
        '--macosx-arch', type=str, default=None, choices=['arm64', 'x86_64'],
        help="MacOS: Architecture to build for, defaults to the host architecture",)
    args = parser.parse_args()

    config_file = "config.ini"
    config = get_ini_conf(config_file)

    # Find cached module name
    if "module_name" not in config or not config["module_name"]:
        module_name = input("Enter a module name: ")
        config["module_name"] = module_name.strip()

    # Check for outdated parameters
    for outdated_param in ["vc_version", "use_lib_eigen", "use_lib_bullet", "use_lib_freetype"]:
        if outdated_param in config:
            print("WARNING: Removing obsolete parameter '" + outdated_param + "', is now auto-detected.")
            del config[outdated_param]

    # Write back config
    # write_ini_conf(config, config_file)

    # Just execute the build script
    make_output_dir(clean=args.clean, macosx_arch=args.macosx_arch)
    run_cmake(config, args)
    run_cmake_build(config, args)

    print("Success!")
    sys.exit(0)
