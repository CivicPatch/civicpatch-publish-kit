# 3. Submitting updates

You publish your files wherever you like, and tell us where they are for each state. We fetch them from there. Links must use HTTPS.

- **In our format.** Give us the URL of your `datapackage.json`, which our SDK writes for you, or of a single JSONL file you replace each time. We read it as it is.
- **In your own format.** Give us the link: a spreadsheet, a CSV, a file on your site. We add an adapter that turns it into our format, and keep what it produces in our open-data repository for your state on GitHub, so you can see exactly what we read.

Together your files are your feed.

### Your feed

`datapackage.json` is a [Data Package](https://datapackage.org/standard/data-package/). It describes your feed and lists your files. It needs `name`, `title`, `description`, `homepage`, `contributors` (each with `title`, `email` and `organization`) and one resource named `updates`, with `format: jsonl` and `path` listing your files from oldest to newest. Add `licenses` if others may reuse your data. Without it, we list your feed as "no license stated".

Each file has one update on each line. Three rules keep a feed readable:

1. Once a file is listed in `path`, don't change it.
2. Put new updates in a new file, and add it to the end of `path`.
3. Every line must be a valid update.

Name your files however you like, and write as often as you like. You can later join old files into one, list it in their place, and leave the old files where they are. Updates we have already read count as duplicates.

We fetch your `datapackage.json` once a day, and when someone at civicpatch asks for it sooner. If it hasn't changed, we stop there. Otherwise we fetch only the files we haven't read. A file over our size limit is skipped, and we say so on your status page.

We check each update when we read it. If one has a problem, your status page shows its `id` and what is wrong. We still use the others.

Your feed is public. Anyone can read every update in it, including ones we refused or hold for review. That includes the contact in your `datapackage.json`.

### Your status page

Your status page lists every update of yours that we refused or held for review, with its `id` and the reason.

An organization roster SHOULD list everyone you know of in that organization. If you only know about some people, send people changes instead.

Both kinds of update use the same records, with any of their fields. A field you send updates that person. A field you leave out changes nothing.

To tell us someone left, send an organization roster without them. People changes can add people or update them, but they can't remove anyone.
