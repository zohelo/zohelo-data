"""One-off: R2 refuses a create-only write over an existing key, single and multipart (scratch keys). Not for merge."""
import json
import tempfile

from boto3.s3.transfer import TransferConfig

from ingestion.common.r2 import req, s3

client, bucket, out = s3(), req("STORAGE_LAKEHOUSE_BUCKET_NAME"), {}
key = "zz_dev_create_only/probe.bin"


def attempt(name, call):
    try:
        call()
        out[name] = "written"
    except Exception as error:  # the refusal is the answer wanted
        out[name] = "refused" if "PreconditionFailed" in str(error) else str(error)[:200]


with tempfile.NamedTemporaryFile() as file:
    file.write(b"0" * (11 << 20))
    file.flush()

    def multipart(condition):
        def add(params, **_):
            if condition:
                params["IfNoneMatch"] = "*"

        client.meta.events.register("before-parameter-build.s3.CompleteMultipartUpload", add, unique_id="probe")
        client.upload_file(file.name, bucket, key, Config=TransferConfig(multipart_threshold=8 << 20))

    client.delete_object(Bucket=bucket, Key=key)
    attempt("put_new_key", lambda: client.put_object(Bucket=bucket, Key=key, Body=b"1", IfNoneMatch="*"))
    attempt("put_again", lambda: client.put_object(Bucket=bucket, Key=key, Body=b"2", IfNoneMatch="*"))
    etag = client.head_object(Bucket=bucket, Key=key)["ETag"]
    attempt("replace_read_version", lambda: client.put_object(Bucket=bucket, Key=key, Body=b"3", IfMatch=etag))
    attempt("replace_old_version", lambda: client.put_object(Bucket=bucket, Key=key, Body=b"4", IfMatch=etag))
    attempt("multipart_over_existing", lambda: multipart(True))
    client.delete_object(Bucket=bucket, Key=key)
    attempt("multipart_new_key", lambda: multipart(True))
    client.delete_object(Bucket=bucket, Key=key)
print("::notice title=create-only probe::" + json.dumps(out))
