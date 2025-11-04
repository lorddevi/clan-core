import { unified } from "unified";
import { VFile } from "vfile";
import remarkRehype from "remark-rehype";
import rehypeStringify from "rehype-stringify";
import remarkParse from "remark-parse";

export async function renderMarkdownToHtml(markdown: string): Promise<string> {
  const file = new VFile({ value: markdown });
  const result = await unified()
    .use(remarkParse)
    // .use(remarkGfm) // Enable GitHub Flavored Markdown if needed
    .use(remarkRehype)
    .use(rehypeStringify)
    .process(file);

  return String(result);
}
