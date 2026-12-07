# 3. Submitting updates

Send updates to `POST /api/v1/updates`. Put your API key in a header: it identifies you.

Send one update as `application/cloudevents+json`. Send several as a JSON array, as `application/cloudevents-batch+json`. You can also upload a JSONL file with one update on each line.

We check each update when it arrives. If one has a problem, we tell you its `id` and what is wrong. We still accept the others.

### Or let us fetch your feed

You can publish your updates as files instead, and we fetch them. Give us the URL of your `datapackage.json`. It must use HTTPS, on a domain you control.

`datapackage.json` is a [Data Package](https://datapackage.org/standard/data-package/). It describes your feed and lists your files. It needs `name`, `title`, `description`, `homepage`, `contributors` (each with `title`, `email` and `organization`) and one resource named `updates`, with `format: jsonl` and `path` listing your files from oldest to newest. Add `licenses` if others may reuse your data. Without it, we list your feed as "no license stated".

Each file has one update on each line. Three rules keep a feed readable:

1. Once a file is listed in `path`, don't change it.
2. Put new updates in a new file, and add it to the end of `path`.
3. Every line must be a valid update.

Name your files however you like, and write as often as you like. You can later join old files into one, list it in their place, and leave the old files where they are. Updates we have already read count as duplicates.

We fetch your `datapackage.json` once a day. If it hasn't changed, we stop there. Otherwise we fetch only the files we haven't read. A file over our size limit is skipped, and we say so on your status page.

Your feed is public. Anyone can read every update in it, including ones we refused or hold for review.

### Your status page

`GET /api/v1/updates/status` lists every update of yours that we refused or held for review, with its `id` and the reason. It covers both ways of sending. Use your API key to read it.

An organization roster SHOULD list everyone you know of in that organization. If you only know about some people, send people changes instead.

Both kinds of update use the same records, with any of their fields. A field you send updates that person. A field you leave out changes nothing.

To tell us someone left, send an organization roster without them. People changes can add people or update them, but they can't remove anyone.
