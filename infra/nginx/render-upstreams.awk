# Only the container's trusted resolver file is read; never application input.
$1 == "nameserver" && $2 ~ /^[0-9a-fA-F:.]+$/ {
    address = $2
    if (index(address, ":")) address = "[" address "]"
    resolvers = resolvers " " address
}
$1 == "search" {
    for (i = 2; i <= NF; i++) {
        if ($i ~ /^[a-zA-Z0-9.-]+$/ && $i ~ /[.]svc[.]/ && suffix == "") {
            suffix = "." $i
        }
    }
}
END {
    if (resolvers == "") {
        print "No valid container DNS resolver found" > "/dev/stderr"
        exit 1
    }
    printf "resolver%s valid=5s ipv6=off;\nresolver_timeout 3s;\n", resolvers
    printf "upstream riskdesk_api { zone riskdesk_api 64k; server api%s:8000 resolve; }\n", suffix
    printf "upstream riskdesk_identity { zone riskdesk_identity 64k; server keycloak%s:8080 resolve; }\n", suffix
}
