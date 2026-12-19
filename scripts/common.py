"""

Common functions for the build system

"""

import glob
import locale
import sys
import subprocess
import platform

from os.path import abspath, dirname, realpath, join, isdir, isfile, exists
from os import makedirs, popen, walk
from sys import argv, stdout, stderr, exit
from panda3d.core import PandaSystem, Filename, ExecutionEnvironment


class MSVCVersion(object):
    def __init__(self, msc_ver, cmake_str, suffix):
        self.version = msc_ver
        self.cmake_str = cmake_str
        self.suffix = suffix

    @property
    def compiler_search_string(self):
        return "MSC v." + str(self.version)

MSVC_VERSIONS = [
    MSVCVersion(1900, "Visual Studio 14 2015", "vc14"),

    MSVCVersion(1910, "Visual Studio 15 2017", "vc14"),
    MSVCVersion(1911, "Visual Studio 15 2017", "vc14"),
    MSVCVersion(1912, "Visual Studio 15 2017", "vc14"),
    MSVCVersion(1913, "Visual Studio 15 2017", "vc14"),
    MSVCVersion(1914, "Visual Studio 15 2017", "vc14"),
    MSVCVersion(1915, "Visual Studio 15 2017", "vc14"),
    MSVCVersion(1916, "Visual Studio 15 2017", "vc14"),

    MSVCVersion(1920, "Visual Studio 16 2019", "vc14"),
    MSVCVersion(1921, "Visual Studio 16 2019", "vc14"),
    MSVCVersion(1922, "Visual Studio 16 2019", "vc14"),
    MSVCVersion(1923, "Visual Studio 16 2019", "vc14"),
    MSVCVersion(1924, "Visual Studio 16 2019", "vc14"),
    MSVCVersion(1925, "Visual Studio 16 2019", "vc14"),
    MSVCVersion(1926, "Visual Studio 16 2019", "vc14"),
    MSVCVersion(1927, "Visual Studio 16 2019", "vc14"),
    MSVCVersion(1928, "Visual Studio 16 2019", "vc14"),
    MSVCVersion(1929, "Visual Studio 16 2019", "vc14"),

    MSVCVersion(1930, "Visual Studio 17 2022", "vc14"),
    MSVCVersion(1931, "Visual Studio 17 2022", "vc14")
]

def get_output_name(macosx_arch=None):
    """ Returns the name of the output dir, depending on the system architecture """
    compiler_suffix = ""
    if is_windows():
        compiler_suffix = "_" + get_panda_msvc_version().suffix

    version_suffix = "panda" + PandaSystem.get_version_string()

    platform_name = PandaSystem.getPlatform().lower()
    if macosx_arch is not None:
        # Each architecture needs its own CMake cache
        platform_name = "osx_" + ("aarch64" if macosx_arch == "arm64" else macosx_arch)

    return platform_name + "_{}_py{}{}{}".format(
        version_suffix, sys.version_info.major,
        sys.version_info.minor, compiler_suffix)


def get_target_name(module_name):
    """ Return the target name, depending on the Python version and platform """
    abi_version = '{0}{1}'.format(*sys.version_info)
    abi_flags = ''
    if sys.version_info < (3, 8):
        abi_flags += 'm'

    if is_windows():
        target_name = module_name + '.cp{0}-win_amd64'.format(abi_version)

    elif is_linux():
        target_name = module_name + ".cpython-{0}{1}-x86_64-linux-gnu".format(abi_version, abi_flags)

    elif is_macos():
        target_name = module_name + '.cpython-{0}{1}-darwin'.format(abi_version, abi_flags)

    else:
        target_name = module_name + '.cpython-{0}{1}'.format(abi_version, abi_flags)

    return target_name


def get_script_dir():
    """ Returns the name of the directory the scripts are located in """
    return dirname(realpath(__file__))


def get_basepath():
    """ Returns the basepath, based on the script dir """
    return join(get_script_dir(), "..")


def get_output_dir(macosx_arch=None):
    """ Returns the output directory where CMake generates the build files into """
    return realpath(join("build", get_output_name(macosx_arch)))


def get_python_dir():
    """ Returns the directory of the python installation """
    return dirname(sys.executable)


def is_subdirectory(base, subdir):
    """ Returns whether subdir is the same or subdirectory of base """
    base_real = realpath(base)
    sub_real = realpath(subdir)
    return sub_real.startswith(base_real)


def is_installed_via_pip():
    """ Returns whether panda3d has been installed via pip and thus has a different path layout """
    import panda3d
    python_base = get_python_dir()
    p3d_module = dirname(panda3d.__file__)
    return is_subdirectory(python_base, p3d_module)


def get_panda_sdk_path():
    """ Returns the path of the panda3d sdk, under windows """
    # Import the base panda3d module
    import panda3d

    # Path of the module
    p3d_module = dirname(panda3d.__file__)
    p3d_sdk = join(p3d_module, "..")

    # Convert it to a valid filename
    fname = Filename.from_os_specific(p3d_sdk)
    fname.make_absolute()
    return fname.to_os_specific()


def get_panda_core_lib_path():
    """ Returns of the path of the core panda3d module, either core.pyd on windows
    or core.so on linux. This is an absolute path """
    import panda3d.core
    return panda3d.core.__file__


def find_in_sdk(folder, filename, on_error=""):
    """ Finds the required folder in the sdk, requiring that it contains the given filename """
    return first_existing_path([folder], required_file=filename, base_dir=get_panda_sdk_path(), on_error=on_error)


def get_panda_lib_path():
    """ Returns the path to the panda3d libraries """
    if is_windows():
        return find_in_sdk("lib", "libpanda.lib")
    elif is_linux() or is_macos() or is_freebsd():
        return dirname(ExecutionEnvironment.get_dtool_name())
    raise NotImplementedError("Unsupported OS")


def get_panda_include_path():
    """ Returns the path to the panda3d includes """
    if is_windows() or is_macos():
        return find_in_sdk("include", "dtoolbase.h")
    elif is_linux() or is_freebsd():
        libpath = get_panda_lib_path()
        search = [
            join(libpath, "../include/"),
            "/usr/include/panda3d",
            "/usr/local/include/panda3d"
        ]
        return first_existing_path(search, "dtoolbase.h")
    raise NotImplementedError("Unsupported OS")


def first_existing_path(paths, required_file=None, base_dir=None, on_error=""):
    """ Returns the first path out of a given list of paths which exists.
    If required_file is set, the path additionally has to contain the given
    filename """
    for pth in paths:
        if base_dir:
            pth = join(base_dir, pth)
        if isdir(pth) and (required_file is None or isfile(join(pth, required_file))):
            return realpath(pth)
    if on_error:
        print_error("\n" + on_error + "\n")
    print_error("We tried to find a folder or file on the following paths:")
    for pth in paths:
        print_error("[-]", realpath(join(base_dir, pth)))
    fatal_error("Failed to locate path")


def is_64_bit():
    """ Returns whether the build system is 64 bit (=True) or 32 bit (=False) """
    return PandaSystem.get_platform() in ["win_amd64"]


def is_windows():
    """ Returns whether the build system is windows """
    return platform.system().lower() == "windows"


def is_linux():
    """ Returns wheter the build system is linux """
    return platform.system().lower() == "linux"

def is_macos():
    """ Returns whether the build system is macos (darwin) """
    return platform.system().lower() == "darwin"

def is_freebsd():
    """ Returns whether the build system is freebsd """
    return platform.system().lower() == "freebsd"


def get_compiler_name():
    """ Returns the name of the used compiler, either 'MSC', 'GCC' or 'CLANG' """
    full_name = PandaSystem.get_compiler()
    compiler_name = full_name.split()[0]
    return compiler_name.upper()


def _find_bundled_interrogate_tool(tool_name):
    """ Returns the path to an executable bundled with the panda3d-interrogate" pip package.
    Returns None if it is not installed.
    """
    # Use importlib.metadata to find the package location as plain import
    # would return this module location instead.
    from importlib import metadata as importlib_metadata

    try:
        dist = importlib_metadata.distribution("panda3d-interrogate")
    except importlib_metadata.PackageNotFoundError:
        return None

    exe_name = tool_name + (".exe" if is_windows() else "")
    for f in dist.files or []:
        if f.name == exe_name:
            tool_path = str(f.locate())
            if isfile(tool_path):
                return tool_path
    return None


def _find_sdk_interrogate_tool(tool_name):
    """ Returns the path to an executable located in the bin directory next to the
    lib directory of a local build of Panda3D.
    Returns None if there is no such executable.
    """
    exe_name = tool_name + (".exe" if is_windows() else "")
    try:
        tool_path = join(get_panda_lib_path(), "..", "bin", exe_name)
    except Exception:
        return None
    return realpath(tool_path) if isfile(tool_path) else None


def get_interrogate_executable():
    """ Returns the path to the interrogate executable.
    Looks first for the one that comes with a local build of Panda3D,
    then for the prebuilt binary from the "panda3d-interrogate" pip package.
    If not found, falls back to the system PATH and assume it is installed with the SDK.
    """
    return (_find_sdk_interrogate_tool("interrogate") or
            _find_bundled_interrogate_tool("interrogate") or
            "interrogate")


def get_interrogate_module_executable():
    """ Same as get_interrogate_executable(), but for interrogate_module """
    return (_find_sdk_interrogate_tool("interrogate_module") or
            _find_bundled_interrogate_tool("interrogate_module") or
            "interrogate_module")


def decode_str(s):
    if isinstance(s, str):
        return s.encode("ascii", "ignore").decode("ascii", "ignore")
    else:
        return str(s)


def fatal_error(*args):
    """ Prints an error to stderr and then exits with a nonzero status code """
    print("\n\n[!] FATAL ERROR:", *[decode_str(i) for i in args], file=stderr)
    exit(1)


def debug_out(*args):
    """ Prints a debug output string """
    print(*[decode_str(i) for i in args])


def print_error(*args):
    """ Prints a debug output string """
    print(*[decode_str(i) for i in args], file=sys.stderr)


def try_makedir(dirname):
    """ Tries to make the specified dir, but in case it fails it does nothing """
    debug_out("Creating directory", dirname)
    try:
        makedirs(dirname)
    except:
        pass


def try_execute(*args, **kwargs):
    """ Tries to execute the given process, if everything wents good, it just
    returns, otherwise it prints the output to stderr and exits with a nonzero
    status code """
    error_formatter = kwargs.get("error_formatter", None) # Fix for Py < 3
    debug_out("Executing command: ", ' '.join(args), "\n")
    try:
        process = subprocess.Popen(args, shell=False, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        line = process.stdout.readline()
        output = line
        while line:
            debug_out(line.decode(locale.getpreferredencoding(), errors="ignore").rstrip("\r\n"))
            line = process.stdout.readline()
            output += line
        process.wait()
        if process.returncode != 0:
            if error_formatter:
                error_formatter(decode_str(output))
            raise Exception("Process had non-zero returncode:", process.returncode)

    except subprocess.CalledProcessError as msg:
        debug_out("Process error:")
        output = msg.output.decode(locale.getpreferredencoding(), errors="ignore")
        if error_formatter:
            error_formatter(decode_str(output))
        else:
            debug_out(output)
        fatal_error("Subprocess returned no-zero statuscode!")


def join_abs(*args):
    """ Behaves like os.path.join, but replaces stuff like '/../' """
    joined = join(*args)
    fname = Filename.from_os_specific(joined)
    fname.make_absolute()
    return fname.to_os_generic()


def get_ini_conf(fname):
    """ Very simple one-lined .ini file reader, with no error checking """
    with open(fname, "r") as handle:
        return {i.split("=")[0].strip(): i.split("=")[-1].strip() for i in handle.readlines() if i.strip()}  # noqa


def split_ini_list(value):
    """ Splits a comma separated .ini value into a list of non-empty strings """
    return [item.strip() for item in (value or "").split(",") if item.strip()]


def _expand_patterns(patterns, base):
    """ Expands the glob patterns relative to base into a list of unique file paths """
    files = []
    for pattern in patterns:
        matches = sorted(glob.glob(join(base, pattern), recursive=True))
        matches = [abspath(match) for match in matches if isfile(match)]
        if not matches and not glob.has_magic(pattern):
            # Only abort if the pattern is a literal path and it doesn't exist.
            # If it's a glob pattern, we just ignore it.
            fatal_error(f"The source file '{pattern}' does not exist")
        for match in matches:
            if match not in files:
                files.append(match)
    return files


SOURCE_EXTENSIONS = (".cpp", ".cxx", ".cc", ".c", ".hpp", ".h", ".i")

# Files generated by interrogate in the source directory, they are added separately
GENERATED_SOURCES = ("interrogate_module.cpp", "interrogate_wrapper.cpp")


def _scan_source_dir(directory):
    """ Returns the sorted source files, matching SOURCE_EXTENSIONS, in the
    given directory and its subdirectories.
    Note: Directories named 'build' are ignored """
    files = []
    for root, dirs, names in walk(directory):
        dirs[:] = sorted(d for d in dirs if d != "build")
        for name in sorted(names):
            if name.lower().endswith(SOURCE_EXTENSIONS) and name not in GENERATED_SOURCES:
                files.append(abspath(join(root, name)))
    return files


def resolve_source_list(config, base="."):
    """ Returns the list of source files, include directories and files to
    interrogate defined by the 'source_dirs', 'sources', 'include_dirs' and
    'interrogate_exclude' options of the config, as a
    (sources, include_dirs, interrogate_sources) tuple of absolute paths.
    If neither 'source_dirs' nor 'sources' is configured, the whole base
    directory is scanned.
    Note: Directories and patterns are relative to base. """
    directories = split_ini_list(config.get("source_dirs"))
    patterns = split_ini_list(config.get("sources"))
    if not directories and not patterns:
        directories = ["."]

    sources = []
    for directory in directories:
        directory = abspath(join(base, directory))
        if not isdir(directory):
            fatal_error(f"The source directory '{directory}' does not exist")
        sources += [source for source in _scan_source_dir(directory) if source not in sources]
    sources += [source for source in _expand_patterns(patterns, base) if source not in sources]

    include_dirs = [abspath(base)]
    for source in sources:
        if dirname(source) not in include_dirs:
            include_dirs.append(dirname(source))
    for include_dir in split_ini_list(config.get("include_dirs")):
        include_dir = abspath(join(base, include_dir))
        if include_dir not in include_dirs:
            include_dirs.append(include_dir)

    excluded = _expand_patterns(split_ini_list(config.get("interrogate_exclude")), base)
    # The protobuf headers are not meant to be wrapped
    interrogate_sources = [source for source in sources if source not in excluded and not source.endswith(".pb.h")]

    return sources, include_dirs, interrogate_sources


def write_ini_conf(config, fname):
    """ Very simple .ini file writer, with no error checking """
    with open(fname, "w") as handle:
        handle.write(''.join("{}={}\n".format(k, v) for k, v in sorted(config.items())))

def get_panda_msvc_version():
    """ Returns the MSVC version panda was built with """
    compiler = PandaSystem.get_compiler()
    for msvc_version in MSVC_VERSIONS:
        if msvc_version.compiler_search_string in compiler:
            return msvc_version

    print("FATAL ERROR: Unable to detect visual studio version of your Panda3D Build!", file=sys.stderr)
    print("Unknown compiler string was: '" + compiler + "'", file=sys.stderr)
    print("", file=sys.stderr)
    print("Known visual studio versions are:", file=sys.stderr)
    for msvc_version in MSVC_VERSIONS:
        print("-", msvc_version.cmake_str, "(" + msvc_version.compiler_search_string + ")", file=sys.stderr)
    print("", file=sys.stderr)
    fatal_error("Unable to determine compiler")

def get_panda_short_version():
    version = PandaSystem.getVersionString().split('.')
    return version[0] + '.' + version[1]

def have_eigen():
    """ Returns whether this panda3d build has eigen support """
    return PandaSystem.get_global_ptr().has_system("eigen")

def have_bullet():
    """ Returns whether this panda3d build has bullet support """
    try:
        import panda3d.bullet
    except Exception as msg:
        return False

    return PandaSystem.get_global_ptr().has_system("Bullet")

def have_freetype():
    """ Returns whether this panda3d build has freetype support """
    return PandaSystem.get_global_ptr().has_system("Freetype")


def get_win_thirdparty_dir():
    """ Returns the path of the thirdparty directory, windows only """
    msvc_suffix = get_panda_msvc_version().suffix

    # The thirdparty directory is named "vc14" for example instead of "vc140"
    if msvc_suffix.endswith("0"):
        msvc_suffix = msvc_suffix[:-1]

    bit_suffix = "-x64" if is_64_bit() else ""
    full_suffix = "-" + msvc_suffix + bit_suffix

    possible_dirs = []

    for base_dir in [".", "..", "../..", "thirdparty", "thirdparty" + full_suffix]:
        for thirdparty_suffix in ["", full_suffix]:
            for folder_suffix in ["", full_suffix]:
                possible_dirs.append(join(
                    base_dir, "thirdparty" + thirdparty_suffix, "win-libs" + folder_suffix))

    error_msg = ("The thirdparty directory could not be found. You can get it from "
                 "https://www.panda3d.org/forums/viewtopic.php?f=9&t=18775 by downloading "
                 "a prebuilt version or by compiling it yourself.")
    return first_existing_path(possible_dirs, base_dir=get_panda_sdk_path(), on_error=error_msg)

def get_macos_sdk_path(osxtarget = None):
    macos_sdk = None
    sdkname = "MacOSX" + osxtarget
    if exists("/Developer/SDKs/%su.sdk" % sdkname):
        macos_sdk = "/Developer/SDKs/%su.sdk" % sdkname
    elif exists("/Developer/SDKs/%s.sdk" % sdkname):
        macos_sdk = "/Developer/SDKs/%s.sdk" % sdkname
    elif exists("/Developer/SDKs/%s.0.sdk" % sdkname):
        macos_sdk = "/Developer/SDKs/%s.0.sdk" % sdkname
    elif exists("/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/%s.sdk" % sdkname):
        macos_sdk = "/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/%s.sdk" % sdkname
    else:
        handle = popen("xcode-select -print-path")
        result = handle.read().strip().rstrip('/')
        handle.close()
        if exists("%s/Platforms/MacOSX.platform/Developer/SDKs/%s.sdk" % (result, sdkname)):
            macos_sdk = "%s/Platforms/MacOSX.platform/Developer/SDKs/%s.sdk" % (result, sdkname)
        else:
            print("Couldn't find any MacOSX SDK for OSX version %s!" % sdkname)
    return macos_sdk

if __name__ == "__main__":

    # Command line scripts

    if len(argv) != 2:
        fatal_error("USAGE: ppython common.py <option>")

    if "--print-sdk-path" in argv:
        stdout.write(get_panda_sdk_path())
        exit(0)

    elif "--print-core-path" in argv:
        stdout.write(get_panda_core_lib_path())
        exit(0)

    elif "--print-lib-path" in argv:
        stdout.write(get_panda_lib_path())
        exit(0)

    elif "--print-include-path" in argv:
        stdout.write(get_panda_include_path())
        exit(0)

    elif "--print-short-version" in argv:
        stdout.write(get_panda_short_version())
        exit(0)

    elif "--print-paths" in argv:
        debug_out("SDK-Path:", get_panda_sdk_path())
        debug_out("LIB-Path:", get_panda_lib_path())
        debug_out("INC-Path:", get_panda_include_path())
        debug_out("Compiler:", get_compiler_name())

    else:
        fatal_error("Unknown options: ", ' '.join(argv[1:]))
