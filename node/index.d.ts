export interface Page {
  url: string; url_sha256: string; status: number | null; ok: boolean;
  error: string | null; title: string; text: string; markdown: string;
  html: string; links: string[];
}
export interface Summary {
  inputs: number; unique: number; duplicates: number;
  succeeded: number; failed: number; resumed: number;
}
export class Crawler {
  constructor(options?: {concurrency?: number});
  fetch(url: string): Promise<Page>;
  parse(html: string, url?: string): Promise<Page>;
  run(source: string, output: string): Promise<Summary>;
}
