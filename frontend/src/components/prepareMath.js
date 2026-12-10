// A line that is only "$$...$$" (e.g. "$$x = 2$$"). remark-math reads such a
// line as inline math, so fractions etc. would render small. Splitting it into
// "$$", formula, "$$" lines makes it a real display block. Indentation is kept,
// so a formula inside a numbered-list step stays in that step.
// Every other line (and anything inside ``` code fences) is left unchanged.
const ONE_LINE_DISPLAY_MATH = /^([ \t]*)\$\$([^$]+)\$\$[ \t]*$/

export function prepareMath(text) {
  let inCodeFence = false
  return text
    .split('\n')
    .map((line) => {
      if (/^\s*(```|~~~)/.test(line)) inCodeFence = !inCodeFence
      if (inCodeFence) return line
      const match = ONE_LINE_DISPLAY_MATH.exec(line)
      if (!match) return line
      const [, indent, formula] = match
      return `${indent}$$\n${indent}${formula.trim()}\n${indent}$$`
    })
    .join('\n')
}
