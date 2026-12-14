# Performance

- Response JSON is validated directly with Pydantic, without building a separate
  Python tree first.
- The validators for each resource type are built once per client.
- Each watch buffers its own events so a slow reader cannot hold up the others.

A name lookup always reads all names, because stopping at the first match would
hide that a name exists twice.

## Measure it yourself

```bash
uv run python benchmarks/clip_v2.py
```

The [benchmark](../benchmarks/clip_v2.py) needs no bridge and no credentials. It
answers requests from memory with 200 lights and prints the median of five samples.

One run on Windows with Python 3.13.8:

| Operation | Median |
| --- | ---: |
| Read 200 lights | 1194 us |
| Find one of 200 lights by name | 1384 us |
| Write one light | 75 us |
| Create a client | 191 us |

In a separate run, delivering a light update to an open `lights.watch()` took
34 µs per event. Timing starts when the in-memory transport queues a prebuilt
SSE message and ends when the iterator returns the parsed event.

Validating the JSON directly lowered the peak allocations for 200 lights from
1318 KiB to 998 KiB. These are local costs. In practice, the network and the bridge
take far longer.
