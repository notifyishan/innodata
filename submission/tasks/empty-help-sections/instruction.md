# Opt-in Omission of Empty Help Sections

Add a boolean parameter 'omit_empty' to the 'section' method of 'HelpFormatter'. When 'omit_empty' is True, the formatter should track the buffer length before entering the section. If no content is written to the buffer during the section context, the section heading and paragraph spacing should be rolled back from the buffer. This requires storing the initial buffer index and checking it upon exit. If the buffer length remains unchanged, pop the added elements.
