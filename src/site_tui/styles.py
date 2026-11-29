"""Embedded Textual CSS (phosphor CRT aesthetic)."""

APP_CSS = """
Screen {
    background: #0a120a;
    color: #7CFF7C;
}

#chrome {
    dock: top;
    height: 3;
    background: #071007;
    border: solid #1f5c1f;
    padding: 0 1;
}

#brand {
    color: #b8ffb8;
    text-style: bold;
    width: 12;
}

#url-display {
    color: #5adf5a;
    width: 1fr;
    content-align: left middle;
}

#meta {
    color: #3a8a3a;
    width: auto;
    content-align: right middle;
}

#body {
    height: 1fr;
    padding: 0 1;
    scrollbar-background: #0a120a;
    scrollbar-color: #2a6a2a;
    scrollbar-color-hover: #4a9a4a;
    scrollbar-color-active: #7CFF7C;
    scrollbar-size-vertical: 1;
}

.heading-1 {
    color: #d4ffd4;
    text-style: bold;
    margin: 1 0 0 0;
}

.heading-2 {
    color: #b8ffb8;
    text-style: bold;
    margin: 1 0 0 0;
}

.heading-3 {
    color: #9aee9a;
    text-style: bold underline;
    margin: 1 0 0 0;
}

.paragraph {
    color: #7CFF7C;
    margin: 0 0 1 0;
}

.list-item {
    color: #6ae66a;
    margin: 0 0 0 1;
}

.quote {
    color: #5adf5a;
    text-style: italic;
    margin: 0 0 1 2;
    border-left: tall #2a6a2a;
    padding-left: 1;
}

.code {
    color: #9aee9a;
    background: #071007;
    margin: 0 0 1 0;
    padding: 0 1;
}

.rule {
    color: #1f5c1f;
    margin: 1 0;
}

.link-btn {
    background: transparent;
    color: #9aff9a;
    text-style: underline;
    border: none;
    padding: 0 1;
    margin: 0 0 0 0;
    height: 1;
    min-width: 8;
    width: auto;
    max-width: 100%;
}

.link-btn:hover {
    background: #143314;
    color: #e8ffe8;
    text-style: bold underline;
}

.link-btn:focus {
    background: #1a4a1a;
    color: #ffffff;
    text-style: bold;
    border: none;
}

#status {
    dock: bottom;
    height: 1;
    background: #071007;
    color: #3a8a3a;
    padding: 0 1;
}

LoadingIndicator {
    color: #7CFF7C;
}

Input {
    background: #071007;
    color: #7CFF7C;
    border: solid #1f5c1f;
    padding: 0 1;
}

Input:focus {
    border: solid #5adf5a;
}

#goto-bar {
    dock: top;
    height: auto;
    background: #071007;
    padding: 0 1 1 1;
    display: none;
}

#goto-bar.visible {
    display: block;
}

#goto-input {
    width: 1fr;
}
"""
