#!/bin/sh
# Compiles like clang, but optimizes only the functions of `hot_functions.txt` for speed and all others for size.
# Blood has one `--opt` for the whole program: `BLOOD_CC=$PWD/tools/clang.sh blood build --opt 2 --lto full ..`
set -eu
hot="$(dirname "$0")/hot_functions.txt"
for argument in "$@"; do
  case "$argument" in
    *.ll)
      awk -v hot="$hot" '
        BEGIN { while ((getline name < hot) > 0) is_hot[name] = 1 }
        /^define / {
          name = $0
          sub(/^[^@]*@"?/, "", name)
          sub(/"?\(.*/, "", name)
          sub(/\$[0-9a-f]+$/, "", name)
          if (!(name in is_hot)) sub(/ #0 /, " #9 ")
        }
        /^attributes #0 = \{/ { cold = $0; sub(/#0 = \{/, "#9 = { minsize optsize", cold) }
        { print }
        END { if (cold != "") print cold }
      ' "$argument" > "$argument.sized"
      mv "$argument.sized" "$argument"
      ;;
  esac
done
case " $* " in
  *" -c "*) exec clang -flto=full "$@" ;;
  *.rsp*) exec clang -flto=full -O2 "$@" ;;
  *) exec clang "$@" ;;
esac
