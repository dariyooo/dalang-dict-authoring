# Deinflection rules (format `dakanji-deinflection-rules`)

A dictionary archive of Yomitan's deinflection rules: `index.json` (with `minimumDaLangVersion`) and exactly one
`{language}-transforms.json`, the rules of one language. DaLang imports it like any dictionary and uses it for
deconjugation.

## Schema

[transforms-schema.json](transforms-schema.json)

* `suffix`, `prefix` and `wholeWord` rules need `inflected` and `base`.
* `other` rules (Yomitan's regex rules) are allowed, the apps skip them.
* Every condition a rule or sub condition uses must be defined in `conditions`.

## Sample

[deinflection-rules-dalang](https://github.com/dariyooo/deinflection-rules-dalang)
