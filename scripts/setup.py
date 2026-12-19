
import shutil
import sys
import multiprocessing
from os import chdir, getcwd, _exit
from os.path import isdir, isfile
from panda3d.core import PandaSystem

from .common import get_output_dir, try_makedir, fatal_error, is_windows
from .common import is_linux, join_abs, get_panda_lib_path, is_64_bit
from .common import try_execute, get_script_dir, get_panda_msvc_version
from .common import have_eigen, have_bullet, have_freetype, print_error
from .common import is_macos, is_freebsd, is_installed_via_pip
from .common import get_win_thirdparty_dir, get_target_name, resolve_source_list


def make_output_dir(clean=False, macosx_arch=None):
    """ Creates the output directory and sets the CWD into that directory. If
    clean is True, the output dir will be cleaned up. """
    output_dir = get_output_dir(macosx_arch)

    # Cleanup output directory in case clean is specified
    if isdir(output_dir) and clean:
        print("Cleaning up output directory ..")
        shutil.rmtree(output_dir)

    try_makedir(output_dir)
    if not isdir(output_dir):
        fatal_error("Could not create output directory at:", output_dir)
    chdir(output_dir)


def handle_cmake_error(output):
    """ Improves the cmake output messages """
    print_error("\n\n\n")
    print_error("-" * 60)
    print_error("\nCMake Error:")

    if "Re-run cmake with a different source directory." in output:
        print_error("You moved the project folder, please add ' --clean' to the command line.")

    elif "No CMAKE_CXX_COMPILER could be found." in output or "No CMAKE_C_COMPILER could be found." in output:
        print_error("Could not find the required compiler!")
        if is_windows():
            print_error("\nPlease make sure you installed the following compiler:")
            bitness = "64 bit" if is_64_bit() else ""
            print_error(get_panda_msvc_version().cmake_str, bitness)
        else:
            print_error("The required compiler is:", PandaSystem.get_compiler())


    print_error("\n")
    print_error("-" * 60)
    print_error("\n\n\n")
    exit(-1)


def run_cmake(config, args):
    """ Runs cmake in the output dir """

    configuration = "Release"
    if config["generate_pdb"].lower() in ["1", "true", "yes", "y"]:
        configuration = "RelWithDebInfo"

    cmake_args = ["-DCMAKE_BUILD_TYPE=" + configuration]
    cmake_args += ["-DPYTHON_EXECUTABLE:STRING=" + sys.executable]
    cmake_args += ["-DSHORT_PROJECT_NAME:STRING=" + config["module_name"]]
    cmake_args += ["-DPROJECT_NAME:STRING=" + get_target_name(config["module_name"])]

    lib_prefix = "lib" if is_windows() else ""

    if is_installed_via_pip():
        fatal_error("Panda3D seems to be installed as a pip package. Since "
                    "no headers are included, we can't build against this version. Please install the "
                    "Panda3D SDK from http://www.panda3d.org/download.php?sdk")

    if is_windows():
        # By default use the same Visual Studio as the one used to build Panda3D.
        cmake_generator = args.cmake_generator
        if cmake_generator is None:
            cmake_generator = config.get('cmake_generator', None)
        if cmake_generator is None:
            cmake_generator = get_panda_msvc_version().cmake_str
        cmake_args += ["-G" + cmake_generator]
        # Specify 64-bit compiler when using a 64 bit panda sdk build
        cmake_args += ["-Ax64"] if is_64_bit() else ["-AWin32"]
        # Specify Windows SDK to use
        windows_sdk = None
        if args.windows_sdk is None:
            windows_sdk = config.get('windows_sdk', None)
        else:
            windows_sdk = args.windows_sdk
        if windows_sdk is not None:
            cmake_args += ["-DCMAKE_SYSTEM_VERSION:STRING=%s" % windows_sdk]
    elif is_macos():
        # Panda is 64-bit only on macOS.
        cmake_args += ["-DCMAKE_CL_64:STRING=1"]
        # Specify MacOSX SDK to use
        macosx_sdk = None
        if args.macosx_sdk is None:
            macosx_sdk = config.get('macosx_sdk', None)
        else:
            macosx_sdk = args.macosx_sdk
        if macosx_sdk is not None:
            cmake_args += ["-DCMAKE_OSX_DEPLOYMENT_TARGET:STRING=%s" % macosx_sdk]
        if args.macosx_arch is not None:
            cmake_args += ["-DCMAKE_OSX_ARCHITECTURES:STRING=%s" % args.macosx_arch]
        if args.use_sdk_path:
            cmake_args += ["-DUSE_SDK_PATH:BOOL=TRUE"]
        else:
            cmake_args += ["-DUSE_SDK_PATH:BOOL=FALSE"]

    # Specify the python version (Windows only)
    if is_windows():
        pyver = "{}{}".format(sys.version_info.major, sys.version_info.minor)
        cmake_args += ["-DPYTHONVER:STRING=" + pyver]

    if args.python_incdir is not None:
        cmake_args += ["-DPYTHON_INCLUDE_DIRS:STRING=" + args.python_incdir]

    # Thirdparty directory
    if is_windows():
        cmake_args += ["-DTHIRDPARTY_WIN_DIR=" + get_win_thirdparty_dir()]
    else:
        cmake_args += ["-DTHIRDPARTY_WIN_DIR="]

    # Libraries
    def is_required(lib):
        if "require_lib_" + lib in config and config["require_lib_" + lib] in ["1", "yes", "y"]:
            return True
        return False

    """
    if is_required("eigen"):
        if not have_eigen():
            fatal_error("Your Panda3D build was not compiled with eigen support, but it is required!")
    """
    # Eigen is always included in 1.9.1 and up
    cmake_args += ["-DHAVE_LIB_EIGEN=TRUE"]
    
    if is_required("bullet"):
        if not have_bullet():
            fatal_error("Your Panda3D build was not compiled with bullet support, but it is required!")
        cmake_args += ["-DHAVE_LIB_BULLET=TRUE"]
    
    if is_required("freetype"):
        if not have_freetype():
             fatal_error("Your Panda3D build was not compiled with freetype support, but it is required!")
        cmake_args += ["-DHAVE_LIB_FREETYPE=TRUE"]

    # Optimization level
    optimize = 3

    if args.optimize is None:
        # No optimization level set. Try to find it in the config
        if "optimize" in config:
            optimize = config["optimize"]
    else:
        optimize = args.optimize

    # Verbose level
    if "verbose_igate" in config:
        cmake_args += ["-DIGATE_VERBOSE=" + str(config["verbose_igate"])]
    else:
        cmake_args += ["-DIGATE_VERBOSE=0"]

    cmake_args += ["-DOPTIMIZE=" + str(optimize)]

    # List of source files
    # The current directory is the output directory, two levels below the source directory
    sources, include_dirs, _ = resolve_source_list(config, join_abs(getcwd(), "..", ".."))
    cmake_args += ["-DSOURCE_FILES:STRING=" + ";".join(sources)]
    cmake_args += ["-DSOURCE_INCLUDE_DIRS:STRING=" + ";".join(include_dirs)]

    # C++ standard
    if "cxx_standard" in config:
        cmake_args += ["-DCXX_STANDARD=" + str(config["cxx_standard"])]

    output = try_execute(args.cmake, join_abs(get_script_dir(), ".."), *cmake_args, error_formatter=handle_cmake_error)


def run_cmake_build(config, args):
    """ Runs the cmake build which builds the final output """

    configuration = "Release"
    if config["generate_pdb"].lower() in ["1", "true", "yes", "y"]:
        configuration = "RelWithDebInfo"

    # get number of cores, leave one for the system though
    num_cores = max(1, multiprocessing.cpu_count() - 1)

    core_option = ""
    if is_linux() or is_macos() or is_freebsd():
        # On linux, use all available cores
        core_option = "-j" + str(num_cores)
    if is_windows():
        # Specifying no cpu count makes MSBuild use all available ones
        core_option = "/m"

    try_execute(args.cmake, "--build", ".", "--config", configuration, "--", core_option)
