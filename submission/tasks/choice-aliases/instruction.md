# Add optional aliases to Choice

Update the Choice class to accept an optional 'aliases' parameter, which is a mapping from alias strings to canonical choices. Validate that all aliases map to existing choices and that no two aliases or choices collide in the normalized namespace. Use the existing normalize_choice method for consistency. Update convert to check both the canonical choice and the provided aliases.
