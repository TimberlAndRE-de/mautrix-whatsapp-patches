#!/bin/bash
set -eu
cd "$(dirname "$0")"
root=$PWD
tmp=$(mktemp -d)
export GOTOOLCHAIN=local
export GOFLAGS="-mod=readonly -trimpath"
test "$(go env GOVERSION)" = go1.27.5
test "$(go env GOOS)/$(go env GOARCH)" = linux/amd64
test -s wa/LICENSE.exceptions
grep -q 'func TestArchiveTransition' wa/pkg/connector/archive_test.go
grep -q 'func TestArchiveViewOnceUpload' wa/pkg/connector/archive_test.go
grep -q 'func TestArchiveStartup' wa/pkg/connector/archive_test.go
grep -q 'func TestArchiveExpiry' mx/bridgev2/archive_test.go
grep -q 'func TestArchiveViewOnce' wa/pkg/msgconv/archive_test.go
for dir in mx wa; do
    cd "$root/$dir"
    test -s LICENSE
    go mod download
    go mod verify
done
cd "$root"
files=$(gofmt -l mx/bridgev2/{archive_test,bridge,disappear,portalbackfill}.go mx/bridgev2/database/disappear.go wa/pkg/msgconv/archive_test.go wa/pkg/connector/{archive_test,config,connector,handlewhatsapp}.go)
test -z "$files" || { echo "$files"; exit 1; }
cd mx
go test -count=1 -vet=off -tags goolm ./bridgev2/...
go vet -stdversion=false -tags goolm ./bridgev2/...
cd ../wa
test "$(go list -m -f '{{.Dir}}' maunium.net/go/mautrix)" = "$root/mx"
go test -count=1 -vet=off -tags goolm ./...
go vet -stdversion=false -tags goolm ./...
# Observe dispatch and substitute synthetic WhatsApp bytes only in this test build.
q="$root/mx/bridgev2/queue.go"
sed '/^func (ul \*UserLogin) QueueRemoteEvent(evt RemoteEvent) EventHandlingResult {/a\ if ArchiveTestQueue != nil { ArchiveTestQueue(evt); return EventHandlingResultSuccess }' "$q" >"$tmp/queue.go"
echo 'var ArchiveTestQueue func(RemoteEvent)' >>"$tmp/queue.go"
media="$root/wa/pkg/msgconv/wa-media.go"
sed 's/data, err := client.Download(ctx, message)/data, err := []byte("synthetic image"), error(nil)/' "$media" >"$tmp/media.go"
grep -q 'synthetic image' "$tmp/media.go"
printf '{"Replace":{"%s":"%s/queue.go","%s":"%s/media.go"}}' "$q" "$tmp" "$media" "$tmp" >"$tmp/overlay.json"
go test -count=1 -v -vet=off -overlay "$tmp/overlay.json" -tags goolm,archive_test ./pkg/connector
sha=$(awk -F'"' '/"commit"/ {print $4; exit}' ../upstream.lock.json)
tag=$(awk -F'"' '/"release_tag"/ {print $4; exit}' ../upstream.lock.json)
expected=$(awk -F'"' '/"version"/ {print $4; exit}' ../upstream.lock.json)
go build -trimpath -buildvcs=false -tags goolm -ldflags="-X main.Commit=$sha -X main.Tag=${tag:-unknown}" -o "$tmp/bridge" ./cmd/mautrix-whatsapp
cd "$tmp"
./bridge --version >version
cat version
grep -Fq "mautrix-whatsapp $expected " version
./bridge -e -c sample.yaml
grep -qx '    disable_view_once: false' sample.yaml
grep -qx '    preserve_messages: false' sample.yaml
sed -i 's/preserve_messages: false/preserve_messages: true/' sample.yaml
if ./bridge -c sample.yaml >startup 2>&1; then exit 1; fi
grep -q 'homeserver.address not configured' startup
grep -qx '    preserve_messages: true' sample.yaml
echo "Archive checks passed"
if [[ $# == 1 ]]; then
    cp ./bridge "$1"
fi
