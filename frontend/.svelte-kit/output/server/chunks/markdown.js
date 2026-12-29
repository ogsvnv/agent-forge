// src/lib/markdown.ts
/** Small, safe Markdown renderer for employee instruction previews. */
function escapeHtml(value) {
	return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}
function renderInline(value) {
	return escapeHtml(value).replace(/\x60([^\x60]+)\x60/g, "<code>$1</code>").replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/(^|[^*])\*([^*]+)\*(?!\*)/g, "$1<em>$2</em>").replace(/~~(.+?)~~/g, "<del>$1</del>");
}
function renderMarkdown(value) {
	const lines = value.replace(/\r\n?/g, "\n").split("\n");
	const blocks = [];
	let index = 0;
	while (index < lines.length) {
		const line = lines[index];
		if (!line.trim()) {
			index += 1;
			continue;
		}
		if (line.startsWith("```")) {
			const code = [];
			index += 1;
			while (index < lines.length && !lines[index].startsWith("```")) {
				code.push(lines[index]);
				index += 1;
			}
			if (index < lines.length) index += 1;
			blocks.push("<pre><code>" + escapeHtml(code.join("\n")) + "</code></pre>");
			continue;
		}
		const heading = /^(#{1,6})\s+(.+)$/.exec(line);
		if (heading) {
			const level = heading[1].length;
			blocks.push("<h" + level + ">" + renderInline(heading[2]) + "</h" + level + ">");
			index += 1;
			continue;
		}
		if (/^\s*(---+|\*\*\*|___)\s*$/.test(line)) {
			blocks.push("<hr>");
			index += 1;
			continue;
		}
		if (/^\s*[-*+]\s+/.test(line)) {
			const items = [];
			while (index < lines.length && /^\s*[-*+]\s+/.test(lines[index])) {
				items.push("<li>" + renderInline(lines[index].replace(/^\s*[-*+]\s+/, "")) + "</li>");
				index += 1;
			}
			blocks.push("<ul>" + items.join("") + "</ul>");
			continue;
		}
		if (/^\s*\d+\.\s+/.test(line)) {
			const items = [];
			while (index < lines.length && /^\s*\d+\.\s+/.test(lines[index])) {
				items.push("<li>" + renderInline(lines[index].replace(/^\s*\d+\.\s+/, "")) + "</li>");
				index += 1;
			}
			blocks.push("<ol>" + items.join("") + "</ol>");
			continue;
		}
		if (/^>\s?/.test(line)) {
			const quote = [];
			while (index < lines.length && /^>\s?/.test(lines[index])) {
				quote.push(renderInline(lines[index].replace(/^>\s?/, "")));
				index += 1;
			}
			blocks.push("<blockquote>" + quote.join("<br>") + "</blockquote>");
			continue;
		}
		const paragraph = [];
		while (index < lines.length && lines[index].trim() && !/^(\x60\x60\x60|#{1,6}\s|\s*[-*+]\s+|\s*\d+\.\s+|>\s?)/.test(lines[index]) && !/^\s*(---+|\*\*\*|___)\s*$/.test(lines[index])) {
			paragraph.push(renderInline(lines[index]));
			index += 1;
		}
		blocks.push("<p>" + paragraph.join("<br>") + "</p>");
	}
	return blocks.join("");
}
export { renderMarkdown as t };

//# sourceMappingURL=markdown.js.map