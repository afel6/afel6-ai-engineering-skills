# Third-party notices

This repo is MIT licensed (see [LICENSE](LICENSE)). One part of it is adapted from another MIT project, and that
project's notice is reproduced here and in the file that carries the adapted part.

## garrytan/gstack

- Source: https://github.com/garrytan/gstack, file `careful/bin/check-careful.sh`. Licence read on 11 December 2026
  at commit 2905d06.
- What is adapted: the list of destructive commands that `scripts/pre-tool-guard.py` blocks (force push, hard reset,
  tree discard, destructive SQL through a database CLI, terraform destroy, kubectl delete, docker system prune, helm
  uninstall, mkfs, dd to a device, chmod 777 on /). No code is copied: gstack's check is a Bash and awk script, and
  the guard's rules are written in Python for this repo. A line-by-line comparison on 11 December 2026 found no
  shared line of 25 characters or more between the two.
- The same notice sits in a comment in `scripts/pre-tool-guard.py`, so it travels with the copy `install.py` puts
  in a skill folder.

```
MIT License

Copyright (c) 2026 Garry Tan

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
