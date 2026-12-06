# Path Suffix Filtering

Add a `suffix` parameter (str | list[str] | None) to the `Path` constructor. If provided, `convert` must validate that the path ends with one of the specified suffixes after all other checks. If validation fails, raise a `BadParameter` with the message: '{name} {filename!r} must have one of the following extensions: {suffixes}'.
