/* dp4_native_render.c - thin entry point for the ROM-free native CLI.
 *
 * All option parsing and rendering live in dp4/lib/cli/native_cli.c.  This
 * binary is built from the public library sources only; it does not load the
 * firmware or link the interpreter.
 */
#include "native_cli.h"

int main(int argc, char **argv)
{
    return dp4_native_cli_main(argc, argv);
}
