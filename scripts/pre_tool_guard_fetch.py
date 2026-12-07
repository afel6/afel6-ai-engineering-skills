"""curl and wget option tables for pre-tool-guard.py, kept beside it.

The guard loads this file by path when it judges a fetch (curl, wget,
iwr, irm, WebFetch) or a command that sets a variable (read and printf
included), and reads from it the hosts the call reaches, read the way curl
reads a URL. Without it each of those calls is blocked. Option tables
follow curl's src/tool_getparam.c and --help all, wget's help text and the
Invoke-WebRequest reference.
"""

import re
from urllib.parse import unquote, urlparse

# Options whose next word is a value (a file, a header, a password, a
# number), not a host, per command: every option that `curl --help all`
# (8.18.0) and wget's --help text show with an argument, except those whose
# value is where the call goes (a proxy, a DNS or DoH server, an IPFS
# gateway, an alt-svc file, wget --base and --domains), which stay judged
# as hosts. Short options are case-sensitive (curl -O takes no value);
# PowerShell parameters (iwr, irm) are not.
FETCH_VALUE_OPTIONS = {
    "curl": frozenset("""
        -o --output -H --header -d --data --data-raw --data-binary --data-urlencode --data-ascii -u --user
        -A --user-agent -X --request -w --write-out -F --form --form-string -T --upload-file -e --referer
        -b --cookie -c --cookie-jar -m --max-time -P --ftp-port -E --cert -U --proxy-user -K --config
        -C --continue-at -D --dump-header -Q --quote -r --range -t --telnet-option -z --time-cond
        -Y --speed-limit -y --speed-time -x --proxy --preproxy --proxy1.0 --socks4 --socks4a --socks5
        --socks5-hostname --url --connect-to --resolve --oauth2-bearer --pass --abstract-unix-socket
        --aws-sigv4 --cacert --capath --cert-type --ciphers --connect-timeout --create-file-mode --crlfile
        --curves --delegation --dns-interface --dns-ipv4-addr --dns-ipv6-addr --ech --egd-file --engine
        --etag-compare --etag-save --expect100-timeout --ftp-account --ftp-alternative-to-user --ftp-method
        --ftp-ssl-ccc-mode --happy-eyeballs-timeout-ms --haproxy-clientip --hostpubmd5 --hostpubsha256
        --hsts --interface --ip-tos --json --keepalive-cnt --keepalive-time --key --key-type --knownhosts
        --krb --libcurl --limit-rate --local-port --login-options --mail-auth --mail-from --mail-rcpt
        --max-filesize --max-redirs --netrc-file --noproxy --output-dir --parallel-max --parallel-max-host
        --pinnedpubkey --proto --proto-default --proto-redir --proxy-cacert --proxy-capath --proxy-cert
        --proxy-cert-type --proxy-ciphers --proxy-crlfile --proxy-header --proxy-key --proxy-key-type
        --proxy-pass --proxy-pinnedpubkey --proxy-service-name --proxy-tls13-ciphers --proxy-tlsauthtype
        --proxy-tlspassword --proxy-tlsuser --pubkey --random-file --rate --request-target --retry
        --retry-delay --retry-max-time --sasl-authzid --service-name --sigalgs --socks5-gssapi-service
        --ssl-sessions --stderr --tftp-blksize --tls-max --tls13-ciphers --tlsauthtype --tlspassword
        --tlsuser --trace --trace-ascii --trace-config --unix-socket --upload-flags --url-query --variable
        --vlan-priority""".split()),
    "wget": frozenset("""
        -O --output-document -o --output-file -a --append-output -P --directory-prefix -U --user-agent
        -e --execute -t --tries -T --timeout -w --wait -Q --quota -l --level -A --accept -R --reject
        -I --include-directories -X --exclude-directories --header --user --password --http-user
        --http-password --post-data --post-file --body-data --body-file --method --report-speed
        --rejected-log --retry-on-http-error --start-pos --progress --bind-dns-address --dns-timeout
        --connect-timeout --read-timeout --waitretry --bind-address --limit-rate --restrict-file-names
        --prefer-family --local-encoding --remote-encoding --metalink-index --cut-dirs --default-page
        --compression --proxy-user --proxy-password --referer --load-cookies --save-cookies --secure-protocol
        --certificate --certificate-type --private-key --private-key-type --ca-certificate --ca-directory
        --crl-file --pinnedpubkey --random-file --egd-file --ciphers --ftp-user --ftp-password --warc-file
        --warc-header --warc-max-size --warc-dedup --warc-tempdir --backups --accept-regex --reject-regex
        --regex-type --exclude-domains --follow-tags --ignore-tags --max-redirect --preferred-location
        --hsts-file""".split()),
}
# Short flags with no value: only these may lead a group like -fsSLo.
NO_VALUE_FLAGS = {"curl": "aNqfGgI0k46jlLMn:Zp#JORSis1235BvVh", "wget": "qvcNkmrpSbxEKHLFd46"}
# Invoke-WebRequest and Invoke-RestMethod parameters (and aliases) that take a
# value other than the URI or a proxy (learn.microsoft.com, PowerShell 7.6).
PS_FETCH_VALUE_OPTIONS = frozenset("""
    -outfile -method -headers -body -contenttype -useragent -timeoutsec -infile -custommethod -cm
    -authentication -certificate -certificatethumbprint -connectiontimeoutseconds -credential -form
    -httpversion -maximumredirection -maximumretrycount -operationtimeoutseconds -proxycredential
    -retryintervalsec -sessionvariable -sv -sslprotocol -token -transferencoding -unixsocket -websession
    -maximumfollowrellink -ml -responseheadersvariable -rhv -statuscodevariable""".split())
# Options that read URLs or options from a file, so the host cannot be
# judged; options whose value is a host (a proxy, curl --url); and options
# whose value sends the connection elsewhere: curl --connect-to
# H1:P1:H2:P2 and --resolve [+]H:P:ADDR[,ADDR], and wget --execute, which
# runs a wgetrc command such as http_proxy = HOST.
FILE_INPUT_OPTIONS = ("--config", "--input-file", "--input-metalink")
HOST_OPTIONS = ("--proxy", "--preproxy", "--proxy1.0", "--socks4", "--socks4a", "--socks5",
                "--socks5-hostname", "--url")
FETCH_LONG_OPTIONS = {"curl": ("--config", "--connect-to", "--resolve") + HOST_OPTIONS,
                      "wget": ("--input-file", "--execute", "--config", "--input-metalink")}
FETCH_SHORT_OPTIONS = {"curl": {"K": "--config", "x": "--proxy"}, "wget": {"i": "--input-file", "e": "--execute"}}
# curl --expand-<option> fills the value from --variable, which the guard does not read.
EXPAND_PREFIX = "--expand-"
# wgetrc names ignore case, underscores and dashes (http_proxy, HTTP-Proxy).
WGETRC_PROXY_COMMANDS = ("httpproxy", "httpsproxy", "ftpproxy")
COLON_OUTSIDE_BRACKETS_RE = re.compile(r":(?![^\[]*\])")
URL_RE = re.compile(r"https?://[^\s'\"<>}]+")
# A redirection word as pre_tool_guard_shell.py splits it (>, 2>, &>, <<<); one
# that ends in &N or &- (2>&1) names no target word.
REDIRECT_RE = re.compile(r"(?:\d+|&)?(?:<<<|<<-|<<|<>|>>|>\||<|>)(?:&(?:\d+-?|-)?)?")
COMPLETE_REDIRECT_RE = re.compile(r".*&(?:\d+-?|-)")
# Where the guard marked an expansion ($HOST, ${X}, %HOST%) in a word, and a
# lone $ that a split left of one. A host that is only expansions is unresolved;
# one that mixes them with literal text is blocked (evil.example${X}).
EXPANSION = "\0"
# curl reads one, two or three slashes after the scheme as two (URL-SYNTAX.md).
SCHEME_SLASHES_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*:)/{1,3}(?=[^/])")
# curl reads a file: URL from this machine: its host may only be empty,
# localhost or 127.0.0.1, so it names no host to judge.
FILE_URL_RE = re.compile(r"file:", re.IGNORECASE)
# A WebFetch URL or url field: its scheme, unless a port follows the colon
# (allowed.example:443 is a host). The WHATWG URL Standard's special schemes
# skip any slashes before the host; file: and other schemes have a host only
# in an authority right after "//" (file:///x and mailto:a@x name none).
URL_SCHEME_RE = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*):(?![0-9])")
SPECIAL_SCHEMES = ("ftp", "http", "https", "ws", "wss")
# Windows downloaders judged like iwr (learn.microsoft.com): Start-BitsTransfer's
# Source (position 0; Destination is position 1) and -ProxyList, the remote name
# of each <remote> <local> pair after bitsadmin /transfer's job name and options,
# and the first word that is not an option of certutil -URLCache. A verb is
# matched in any case, led by - or / (// as Git Bash passes it).
BITS_HOST_OPTIONS = ("-source", "-proxylist")
BITS_VALUE_OPTIONS = frozenset("""
    -destination -authentication -credential -description -httpmethod -displayname -priority -transferpolicy
    -aclflags -securityflags -usestoredcredential -proxyauthentication -proxybypass -proxycredential
    -proxyusage -retryinterval -retrytimeout -maxdownloadtime -transfertype -customheaders -notifyflags
    -notifycmdline -certstorelocation -certstorename -certhash""".split())
BITS_OPTIONS = BITS_VALUE_OPTIONS | frozenset(BITS_HOST_OPTIONS)
BITSADMIN_FLAGS = ("download", "upload", "dynamic")
BITSADMIN_VALUE_FLAGS = ("priority", "aclflags")
# Variables that send a fetch through a proxy: <protocol>_proxy and all_proxy,
# in any case (no_proxy only lists hosts that skip one). And variables that
# point curl or wget at another config file: always, or for the home
# folders, beside a fetch in the same command.
PROXY_ENV_RE = re.compile(r"[a-z0-9]+_proxy")
CONFIG_ENV = ("curl_home", "wgetrc", "xdg_config_home")
HOME_ENV = ("home", "userprofile", "appdata")
# The variable an assignment sets: NAME, NAME[i] and NAME+ (Bash's +=), and
# PowerShell's $env:NAME and ${env:NAME}, after a [type] cast, before =, +=,
# -=, *=, /=, %= or ??=.
TARGET_RE = re.compile(r"(?:\[[^\]]*\])*(?:\$\{env:|\$env:|env:)?([A-Za-z_][A-Za-z0-9_]*)\}?"
                       r"(?:\[[^\]]*\])?(?:[-+*/%]|\?\?)?", re.IGNORECASE)
PS_OPERATOR_RE = re.compile(r"(?:[-+*/%]|\?\?)?=")
# Builtins that store what they read in a variable they name: read NAME,
# mapfile NAME, readarray NAME, printf -v NAME.
READ_BUILTINS = ("read", "mapfile", "readarray")


def _url_host(url):
    """The host of url as written, or None when it has none or does not parse.
    A word with no scheme is read as host[:port][/path], the way curl reads it."""
    folded = SCHEME_SLASHES_RE.sub(r"\1//", url)
    try:
        return urlparse(folded if "://" in folded else "//" + folded).hostname or None
    except ValueError:
        return None


def _decoded(host):
    """A host percent-decoded (as curl and browsers decode it), lowercased, trailing dot dropped."""
    return unquote(host).lower().rstrip(".") or None


def host_of(url):
    """The lowercased, percent-decoded host a WebFetch URL or url field names,
    read only from its authority, or None. One to three slashes after a special
    scheme (http, https, ws, wss, ftp) are read as two; any other scheme has a
    host only right after "//", so a file: path segment is never one. A word
    with no scheme is read as host[:port][/path]."""
    scheme = URL_SCHEME_RE.match(url)
    rest = url[scheme.end():] if scheme else "//"
    special = scheme is not None and scheme.group(1).lower() in SPECIAL_SCHEMES
    if not (special and rest.startswith("/")) and (not rest.startswith("//") or rest.startswith("///")):
        return None
    host = _url_host(url)
    return _decoded(host) if host else None


def _takes_value(name, option):
    """True when the next word is option's value. A short group (-fsSLo)
    hands it to its last letter only when every other letter is a known
    no-value flag; otherwise the next word is judged as a host."""
    if name not in FETCH_VALUE_OPTIONS:
        return option.lower() in PS_FETCH_VALUE_OPTIONS
    table = FETCH_VALUE_OPTIONS[name]
    if option.startswith("--") or len(option) <= 2:
        return option in table
    return "-" + option[-1] in table and all(letter in NO_VALUE_FLAGS[name] for letter in option[1:-1])


def _option_values(name, args):
    """(long option, value) for each curl or wget option in FETCH_LONG_OPTIONS,
    in any spelling: -K f, -sKf, --config f, --execute=cmd, or a long prefix."""
    shorts = FETCH_SHORT_OPTIONS.get(name, {})
    for i, arg in enumerate(args):
        following = args[i + 1] if i + 1 < len(args) else ""
        if arg.startswith("--"):
            given, equals, value = arg.partition("=")
            matches = [option for option in FETCH_LONG_OPTIONS[name] if option.startswith(given)]
            if matches and len(given) > 3:
                yield given if given in matches else matches[0], value if equals else following
        elif shorts and arg.startswith("-"):
            # Letters are read up to one that takes a value; an unknown letter may take none.
            for j, letter in enumerate(arg[1:], 2):
                if letter in shorts:
                    yield shorts[letter], arg[j:] or following
                if letter in shorts or "-" + letter in FETCH_VALUE_OPTIONS[name]:
                    break


def _route_targets(option, value):
    """The addresses a curl --connect-to (H1:P1:H2:P2) or --resolve
    ([+]H:P:ADDR[,ADDR]...) value sends the connection to, or None."""
    fields = COLON_OUTSIDE_BRACKETS_RE.split(value)
    if option == "--connect-to":
        return None if len(fields) != 4 else [fields[2]] if fields[2] else []
    if len(fields) < 3:
        return None
    addresses = ":".join(fields[2:]).split(",")
    return ["[%s]" % each if ":" in each and not each.startswith("[") else each for each in addresses if each]


def _wgetrc_hosts(command):
    """The proxy host a wgetrc command (wget -e) sets, or None for input =
    FILE. Command names ignore case, underscores and dashes."""
    key, equals, value = command.partition("=")
    key = re.sub(r"[-_\s]", "", key).lower()
    if key == "input":
        return None
    return [value.strip()] if equals and key in WGETRC_PROXY_COMMANDS else []


def _routed_hosts(name, args):
    """Hosts a curl or wget call reaches through its options, or None when
    it reads URLs from a file or a routing value does not parse."""
    hosts = []
    for option, value in _option_values(name, args) if name in FETCH_LONG_OPTIONS else ():
        if option in FILE_INPUT_OPTIONS:
            return None
        if option in HOST_OPTIONS:
            found = [value]
        else:
            found = _wgetrc_hosts(value) if option == "--execute" else _route_targets(option, value)
        if found is None:
            return None
        hosts += found
    return hosts


def _ps_arguments(args):
    """PowerShell arguments: words a comma joins into one list (a, b or a ,b) as one word."""
    joined = []
    for arg in args:
        if joined and (joined[-1].endswith(",") or arg.startswith(",")):
            joined[-1] += arg
        else:
            joined.append(arg)
    return joined


def _bits_sources(args):
    """The words Start-BitsTransfer fetches from: each element of the -Source
    and -ProxyList lists (also as a prefix, -Sou, or glued, -Source:URL), else
    of its first positional argument; -Destination and the other named values
    are skipped."""
    hosts, positional, take, named = [], [], None, False
    for arg in _ps_arguments(args):
        if take is not None:
            hosts += [arg] if take else []
            take = None
            continue
        if not arg.startswith("-"):
            positional.append(arg)
            continue
        option, colon, value = arg.partition(":")
        matches = {each for each in BITS_OPTIONS if len(option) > 2 and each.startswith(option.lower())}
        if matches:
            judged = not matches.isdisjoint(BITS_HOST_OPTIONS)
            named = named or "-source" in matches
            hosts += [value] if colon and judged else []
            take = None if colon else judged
    return [part for word in hosts + positional[:0 if named else 1] for part in word.split(",") if part]


def _verb_at(args, verb):
    """The index of a bitsadmin or certutil verb (/transfer, -urlcache) in any
    case, led by - or /, or None."""
    return next((i for i, arg in enumerate(args) if arg[:1] in "-/" and arg.lstrip("-/").lower() == verb), None)


def _bitsadmin_remotes(args):
    """The remote names bitsadmin /transfer reaches: after the job name, the
    first word of each <remote> <local> pair, /download, /upload, /dynamic and
    the values of /priority and /ACLflags skipped. None for another verb."""
    at = _verb_at(args, "transfer")
    if at is None:
        return None
    words, skip = [], False
    for arg in args[at + 1:]:
        flag = arg.lstrip("-/").lower() if arg[:1] in "-/" else None
        if skip:
            skip = False
        elif flag in BITSADMIN_VALUE_FLAGS:
            skip = True
        elif flag not in BITSADMIN_FLAGS:
            words.append(arg)
    return words[1::2]


def _urlcache_url(args):
    """The URL certutil -URLCache fetches: its first word that does not start
    with - or /. None for another verb."""
    if _verb_at(args, "urlcache") is None:
        return None
    return [arg for arg in args if arg[:1] not in "-/"][:1]


DOWNLOADERS = {"start-bitstransfer": _bits_sources, "bitsadmin": _bitsadmin_remotes, "certutil": _urlcache_url}


def fetch_hosts(name, args):
    """Hosts a fetch reaches: every argument that is not an option, an
    option's value, a redirection target or a file descriptor, plus any
    http(s) URL and routing value (for a Windows downloader, the words
    DOWNLOADERS picks and any http(s) URL, or nothing for a verb that does not
    download). Returns (hosts, unresolved): a host from a variable; or None
    when the guard cannot read where the call goes."""
    if name in DOWNLOADERS:
        found = DOWNLOADERS[name](args)
        urls = [] if found is None else [url for arg in args for url in URL_RE.findall(arg)]
        return _hosts((found or []) + urls)
    routed = _routed_hosts(name, args)
    if routed is None or (name == "curl" and any(arg.startswith(EXPAND_PREFIX) for arg in args)):
        return None
    skip = False
    candidates = routed + [url for arg in args for url in URL_RE.findall(arg)]
    for arg in args:
        if skip:
            skip = False
        elif REDIRECT_RE.fullmatch(arg):
            skip = not COMPLETE_REDIRECT_RE.fullmatch(arg)
        elif arg.startswith("-"):
            skip = _takes_value(name, arg)
            candidates += _option_host(name, arg)
        else:
            candidates.append(arg)
    return _hosts(candidates)


def _option_host(name, arg):
    """The value an option word carries that is judged as a host: an iwr or irm
    -Name:VALUE whose parameter takes no other value, or a curl or wget
    --name=VALUE whose option the value table does not list (--dns-servers=,
    --doh-url=, wget --domains=, a prefix such as --output-docu=)."""
    if name not in FETCH_VALUE_OPTIONS:
        option, colon, value = arg.partition(":")
        return [value] if colon and option.lower() not in PS_FETCH_VALUE_OPTIONS else []
    given, equals, value = arg.partition("=")
    return [value] if equals and given.startswith("--") and given not in FETCH_VALUE_OPTIONS[name] else []


def _hosts(candidates):
    """(hosts, unresolved) for candidate words, their expansions marked by the
    guard: unresolved when a host is only expansions. A host that mixes
    expansions with literal text, or that does not parse, is None (blocked)."""
    hosts, unresolved = [], False
    for candidate in candidates:
        if FILE_URL_RE.match(candidate):
            continue
        host = _url_host(candidate.replace("$", EXPANSION))
        if host and not host.strip(EXPANSION):
            unresolved = True
        else:
            hosts.append(_decoded(host) if host and EXPANSION not in host else None)
    return hosts, unresolved


def _target(word):
    """The lowercased variable an assignment target sets (http_proxy+,
    $env:HTTP_PROXY, a[0]), or None."""
    match = TARGET_RE.fullmatch(word.rstrip(","))
    return match.group(1).lower() if match else None


def _route(name, fetching):
    """'config' for a variable that points curl or wget at another config file,
    'proxy' for one that sends a fetch through a proxy, else None."""
    if name in CONFIG_ENV or (fetching and name in HOME_ENV):
        return "config"
    return "proxy" if name not in (None, "no_proxy") and PROXY_ENV_RE.fullmatch(name) else None


def _values_after(first, marked):
    """A PowerShell assignment's values: first, then every later word up to a
    # comment, operators dropped (one statement may chain several)."""
    values = [first]
    for value in marked:
        if value.startswith("#"):
            break
        values += [] if PS_OPERATOR_RE.fullmatch(value) else [value.rstrip(",")]
    return values


def env_routes(words, marked, fetching):
    """Hosts a segment's variable assignments send fetches through: NAME=value,
    NAME+=value or NAME[i]=value in one word (a prefix, env, export, declare,
    cmd's set), and PowerShell's $env:NAME or ${env:NAME} (one of several
    targets, after a [type] cast) before any assignment operator, glued or
    apart, whose values are every later word. marked: words with their
    expansions marked by the guard. Returns (hosts, unresolved), or None when
    one points curl or wget at another config file. One pass over the words."""
    values, pending, after = [], [], None
    for i, word in enumerate(words):
        left, equals, _ = word.partition("=")
        operator = PS_OPERATOR_RE.match(word) if pending else None
        if operator is not None or (equals and "$" in left):
            routes = {_route(name, fetching) for name in pending + ([] if operator else [_target(left)])}
            first = marked[i][operator.end():] if operator else marked[i].partition("=")[2]
            after = (first, i + 1) if after is None and "proxy" in routes else after
            pending = []
        elif "$" in word and _target(word) is not None:
            pending.append(_target(word))
            routes = set()
        else:
            routes = {_route(_target(left), fetching)} if equals else set()
            values += [marked[i].partition("=")[2]] if "proxy" in routes else []
            pending = []
        if "config" in routes:
            return None
    values += [] if after is None else _values_after(after[0], marked[after[1]:])
    return _hosts([value for value in values if value])


def reads_route(name, args):
    """True when read, mapfile or readarray (any argument) or printf -v names a
    proxy or config variable, whose value the guard cannot read."""
    if name == "printf":
        targets = [arg[2:] or following for arg, following in zip(args, args[1:] + [""]) if arg.startswith("-v")]
    elif name in READ_BUILTINS:
        targets = [arg[2:] if arg.startswith("-") else arg for arg in args]
    else:
        return False
    names = [_target(target) for target in targets if target]
    return any(each in CONFIG_ENV or (each != "no_proxy" and PROXY_ENV_RE.fullmatch(each)) for each in names if each)
