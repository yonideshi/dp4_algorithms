/* native_cli.h - ROM-free command-line front end for the native library. */
#ifndef DP4_NATIVE_CLI_H
#define DP4_NATIVE_CLI_H

#ifdef __cplusplus
extern "C" {
#endif

/* argv/argc as for main(); returns 0 on success, 1 on a runtime error and 2
 * on a usage error. */
int dp4_native_cli_main(int argc, char **argv);

#ifdef __cplusplus
}
#endif
#endif /* DP4_NATIVE_CLI_H */
