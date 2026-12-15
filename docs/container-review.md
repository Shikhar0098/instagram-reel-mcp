# Phase 2A.1 release review

**Hold external deployment for risk review.** This candidate targets one trusted owner in a private Space. Nothing was deployed. PR #1 tip `5249144` and cherry-pick `e832823` on PR #2 have identical Git trees (`ea4bb4439f90d856a1a9e45ceb4184576000f853`). Later changes retain the URL regressions, operating system TLS trust, Flite fallback and upgraded frontend lockfile. PR #1 can be closed as superseded if #2 is retained.

## Runtime selection

We pulled and scanned official Python 3.12 Linux amd64 images before application installation. Counts include language packages. Sizes use decimal MB from Docker.

| Base | MB | Critical | High | Assessment |
|---|---:|---:|---:|---|
| slim-trixie | 119 | 0 | 56 | Current Debian stable with glibc and compatible inference wheels. Selected and pinned by digest. |
| slim-bookworm | 124 | 2 | 85 | Older release with more findings in this snapshot. |
| alpine | 49 | 0 | 0 | musl. No compatible CTranslate2 wheel in the lock. Requires a separate native build and validation. |

The refreshed Trixie digest matched the original floating slim tag. Changing tags alone would leave the media dependencies in place. A dedicated stage builds FFmpeg and FFprobe 9.1 with shared libraries, selected codecs and local protocols. The final image omits the compiler, FFmpeg headers, desktop stack and Debian's full FFmpeg package graph. yt-dlp and Python perform remote retrieval. General-purpose transcoding, unusual codecs and direct FFmpeg network inputs are outside the runtime profile.

Before pinning the archive SHA-256 we verified the [upstream signature](https://ffmpeg.org/download.html) with key `FCF986EA15E6E293A5644F10B4322F04D67658D8`. Refresh the signature, hash and base digests when upgrading. Track [FFmpeg advisories](https://ffmpeg.org/security.html) separately. Trivy cannot fully assess source builds, embedded libraries, PyAV's bundled codecs or the copied Node binary. Keep the corresponding source and build instructions available for LGPL compliance if distributing the image.

## Scan comparison

Trivy 0.77.0 scanned both saved images with database timestamp 2026-12-15 07:15 UTC. Offline scanning used the same cached database. No severity filter, ignore file, VEX or unfixed-finding exclusions were used. Package/advisory pairs count a CVE once per affected binary package.

| Metric | Original e5329305040d | Candidate c9c382781a09 |
|---|---:|---:|
| Size | 1,233 MB | 802 MB |
| Debian packages | 293 | 89 |
| Critical | 3 | 0 |
| High | 71 | 47 |
| Distinct high CVEs | 33 | 11 |
| Medium | 342 | 61 |
| Low | 222 | 68 |
| Unknown severity | 301 | 16 |
| Total | 939 | 192 |

### Critical findings removed

The original FFmpeg binary loaded both flagged libraries. The candidate omits both Debian packages. Shared-library checks cover both tools.

- [CVE-2026-115490](https://security-tracker.debian.org/tracker/CVE-2026-115490) concerns TLS 1.3 client key establishment. [CVE-2026-116375](https://security-tracker.debian.org/tracker/CVE-2026-116375) concerns SNI-based client authentication after HelloRetryRequest. Both were assigned to `libmbedcrypto16` 3.6.6-0.1~deb13u1 via librist. Its presence alone did not establish an affected handshake. Python uses OpenSSL and the application runs no mbedTLS server. Debian references upstream 3.6.8 but listed no Trixie fix. The new media stage omits RIST and networking.
- [CVE-2026-6653](https://security-tracker.debian.org/tracker/CVE-2026-6653) concerns an XML internal subset use-after-free and denial of service. Debian's `libxml2` 2.12.7+dfsg+really2.9.14-2.1+deb13u3 contains older code despite its version prefix. The upstream fix is in 2.11.0. Debian postponed the Trixie fix. The application accepts video rather than XML documents, but the former media graph loaded this parser. The new stage omits it.

### Remaining high findings

Trivy reported **no fixed versions** for the installed packages. These are feature-level exposure assessments. They cannot establish absence of exploitability. Retain the private boundary, refresh Debian updates and rescan before release.

| Packages | CVEs | Exposure and mitigation |
|---|---|---|
| bsdutils, libblkid1, liblastlog2-2, libmount1, libsmartcols1, libuuid1, login, mount, util-linux | CVE-2026-76642, CVE-2026-78408, CVE-2026-78409, CVE-2026-78410 | Privileged mount helpers and namespace operations. The service does not invoke them. Keep UID 1000, avoid privileged mode and host mounts, drop capabilities where supported. |
| libsqlite3-0 | CVE-2026-119373, CVE-2026-119374, CVE-2026-119379 | FTS5 and changeset processing can cause denial of service or code execution. Python includes SQLite. The analyser does not open uploaded databases or apply changesets. Isolate media from application state. |
| libncursesw6, libtinfo6, ncurses-base, ncurses-bin | CVE-2025-69720 | Buffer overflow in infocmp. The executable is present but the app does not process terminal definitions. Keep the service non-interactive and restrict shell access. |
| libsystemd0, libudev1 | CVE-2026-16742 | Local privilege escalation in systemd-homed. The libraries are present. The container uses tini and does not run homed. Avoid host service sockets. |
| libacl1 | CVE-2026-54369 | Local ACL symlink handling. Avoid shared writable mounts and privileged file maintenance. Keep private storage and generated filenames. |
| perl-base | CVE-2026-9538 | Archive::Tar can exhaust memory on malformed input. The service never unpacks user archives with Perl. Keep the upload allowlist. |

**Coverage caveat.** The separate Debian libexpat1 package disappeared with the FFmpeg graph, but Python still reports embedded Expat 2.9.0. Treat CVE-2026-113351, CVE-2026-115506, CVE-2026-117610, CVE-2026-118370 and CVE-2026-137992 as unresolved for review of Python XML paths. These involve resource exhaustion and parser errors. Direct input is restricted to media and canonical Instagram links, but third-party retrieval may parse provider metadata. Monitor CPython and Expat updates, restrict egress and retain deadlines and memory limits. Do not count these five as proven fixes.

## Compatibility checks

- The original 59 tests passed. The final run including two new Space host regressions passed 61 tests in 33.74 seconds with both live Instagram and CPU Base transcription enabled. The host generates test videos with a full FFmpeg install.
- The production image separately passed six media fixtures covering H.264/AAC, HEVC/AAC, AV1/Opus, VP9/Opus, VP8/Vorbis and MPEG-4/AAC in MP4, MOV, MKV, WebM and M4V. The test verifies probing, grayscale decoding, JPEGs, WAV audio, level measurements, local protocols and linkage. It caught a scaling difference during development. Accurate rounding restores the expected two shots across adjoining fades. Chromium confirmed six shots, six transitions, twelve frames and speech on the 30-second browser fixture.
- Both endpoints and upload returned 401 without credentials. The authenticated SDK discovered the Python tools and called the React tool with public Instagram media. The image runs under UID 1000, caches the model in a writable directory and exposes only port 7860. Node stays on loopback.
- [Spaces overview](https://huggingface.co/docs/hub/spaces-overview), [Docker](https://huggingface.co/docs/hub/spaces-sdks-docker), [hardware](https://huggingface.co/docs/hub/spaces-gpus) and [configuration](https://huggingface.co/docs/hub/spaces-config-reference) confirm private visibility, Docker support, free CPU Basic with 2 vCPUs, 16 GB RAM, 50 GB ephemeral storage and idle sleep after 48 hours. The metadata suggests hardware and does not select it. Set Private and CPU Basic explicitly. The app handles both HF_SPACE_HOST and legacy SPACE_HOST including comma-separated domains.
- The cloud test simulated the Space environment. The private gateway, header forwarding, cold build and model download on that network, Instagram reachability and ChatGPT rendering remain unverified. Follow [private setup](private-space.md) only after approval. No public deployment or provider account changes were made.

### Reproduce the image checks

Run on a cloud builder with Docker BuildKit, full FFmpeg encoders, and Trivy. Use the managed CA option in the setup guide if needed. For a new review refresh Trivy's database and rescan both saved images on the same snapshot.

```sh
docker build -t reel:phase2a1 .
scripts/check-media-image.sh reel:phase2a1
trivy image --scanners vuln --format json --output candidate.json reel:phase2a1
```

## Resource measurements

The production image ran in rootless Docker on a cloud AMD EPYC host. CPU affinity was applied to the app before startup and inherited by workers. The daemon lacks a CPU cgroup controller. This approximates scheduling on two logical CPUs, without reproducing provider throttling, disk, RAM limits or networking. The monitor sampled process CPU and RSS around every 50 ms. CPU percentages use 100% per logical core. Summed RSS can double-count shared pages or miss peaks. Times exclude upload, server startup and model download, and include tool work and model loading as applicable.

| Workload | CPUs | Wall time | Average CPU | Peak RSS |
|---|---:|---:|---:|---:|
| 60.1 s 720×1280 synthetic upload, 12 frames and Base INT8 speech | 2 | 8.78–9.31 s | 140–142% | 585–655 MiB |
| Same upload | 4 | 7.80–8.83 s | 163–164% | 594–621 MiB |
| Public Reel CDUMkliABpa via Node and Python | 2 | 7.11 s | 98% | 579 MiB |
| Same public Reel | 4 | 8.62 s | 110% | 579 MiB |
| Public Reel Chunk8-jurw via Node and Python | 2 | 4.29 s | 60% | 283 MiB |
| Same public Reel | 4 | 4.06 s | 64% | 296 MiB |

Three two-CPU and two four-CPU upload calls were measured, plus one call per Reel per configuration. Two initial two-CPU samples also observed a Python process with wider affinity. A dedicated repeat sampled the server, Node, worker and FFmpeg threads on CPUs 0 and 1 only. That verified upload took 9.31 s at 141% CPU with 585 MiB peak RSS. Network variation can dominate live calls. These small samples cannot establish throughput under load.
