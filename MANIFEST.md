# MANIFEST — m9-source-release (2026-12-18)

Prepared locally, approved for upload 2026-12-18. Mac files unchanged (read-only copy).

## Included

| File | Bytes | SHA-256 |
|---|---:|---|
| BUILDING.md | 1368 | 26ce8848bdc7cab9a061005d5896d971bf483a73cda45b3ba36bb8cfce3a7740 |
| LICENSE | 1068 | 6e22c8ee5bacc11b4a95e261ec3c0281355b5ecaca065e4786d9d05b28b64836 |
| README.md (merged with repo usage) | 3245 | 90a04c9e02696285bdc54ff9a8c11f111109b9c8c90cdd88bfba16818d0c01ef |
| promo/01-hero.jpg | 248556 | c32a052362f5f3b69ded82e368497d5833827f43526116fd33c0372b94cbeeb3 |
| promo/02-color.jpg | 497899 | b3200c675e9416c0ac9d5e3e8208d2c7640f3902e8c1574ce7c704bd784a606f |
| promo/03-menu.jpg | 217414 | b7e74328dc3e3de5db29f9a94dd132f88ca6c70902fe87cc562acf42b5f3f9bf |
| promo/04-pipeline.jpg | 163969 | fd68e6d4580a1876500e1f606ff4442ea1d1dcda0811c534dd9009f3d287e495 |
| src/film-sd/boot.py | 6371 | b5658fb575a9228493592e3b7e8359763ebbcb063016f7b64985febc30a04917 |
| src/film-sd/boot_test.py | 7961 | a004a4ee8e44175d07bb9e809b4ff4d0ea64f5c8463fb1156275a023a81dfd5d |
| src/film-sd/candidate_sd.py | 3675 | b5a3ea6892dc8bcb92ed52de1e06cedfe15b790e4e39d077018d8f618d83df8c |
| src/film-sd/card_test.py | 7510 | dcdc3a7da67f30e08047840919a57084ac1a849067cdf7b680355681e19f4875 |
| src/film-sd/film.py | 6590 | 156195cc3f34da0dc6b3d56f6940b540875b1b708049b266cd24fbf661ba1081 |
| src/film-sd/menu_vm.py | 7468 | 8e8045f7cc71f553d4896627138e17bfc96d9ee02ac4895f551fdb34c6f34e2a |
| src/film-sd/notice.py | 6487 | 7b1a986c01428277b484b0101c469fc608f537461a3ea4af584f02e60c777d9f |
| src/film-sd/paired.py | 3036 | 16e9db8f8be9154982d7c34b5e77f51f18d7888a8522fcfd1dc16412f103ae67 |
| src/film-sd/preview3.py | 13316 | c245c1946f32ca5900e120e5f4a86841468161054b7f94fc71dbb984321eb15a |
| src/film-sd/preview3_test.py | 4383 | 4b6514aba161b764b66f0176053f34df4a03a9f6138aaf08510a132a7c509331 |
| src/film-sd/runtime_vm.py | 43127 | e4379ea7642d686ceabab8f5e5d7bb5d7bef3828c3ce486870961eb62f0f232b |
| src/film-sd/switch.py | 3950 | 76645463691c6d1622b640657501b9a463fe0281c14b3431ba0c691b915b5865 |
| third-party/LICENSE-upstream-ProMax | 1064 | d8ad6200ae69c8be74b0fc67b08a0b081f05e52b8ff53143104d42433132d83e |
| tools/gr2_export_reference.mjs | 1713 | 76f944b945efbd5b5fa8594545e9d3417730229de660f82d54fc2fe02693ac02 |
| tools/gr2_positive_reference.py | 21284 | 427f2910d03dc04392fcd6ad924625cdec4a7c7077226bbaa70d06320a3208e5 |
| tools/m9_curve_switch.py | 10168 | 9b129de36e60bab7ccbe724ac80da7ffa8743f9e54a79dbea9a749f513e1fca0 |
| tools/m9_positive_fit.py | 6166 | b49380116a037a9f25418efe775d9f17febc5c876709b29a9f841e58c0dbf1d7 |

## Excluded by design

- Yingze preset conversion material, GR reference material, photo/network samples
- Old firmware packages, sealed parallel-JPEG scripts, GNU toolchain/GDB source
- Internal task reports, __pycache__, promo v1/v2 (v2 contained incorrect dual-chip/four-core claims)
- Upstream Pro Max code (referenced with licence + credits, not mirrored)

## Scan results

- Full-text scan of included text for local usernames, absolute home paths, emails, token/password/secret/api-key patterns and private-key headers: no hits except the ordinary word `token` as a parser function name.
- Python syntax check: `py_compile` passed for all included .py files.
- Promo images: set-v3 four images only.

## Open risks before upload

1. Film-SD imports helper modules not in this tree (bench, playback, build41, positive, burst, virtual_update, radial_cpu, color_cpu, etc.), so it is not yet a reproducible one-command build. BUILDING.md states this plainly.
2. Simulator print wording neutralised before upload (no four-core claim).
3. Confirm Film-SD snapshot corresponds exactly to published RC3 firmware before claiming correspondence.
4. RC3 real-camera verification remains unreported; README states this.
