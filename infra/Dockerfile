FROM public.ecr.aws/lambda/python:3.12
COPY requirements.txt .
RUN pip install --no-cache-dir --require-hashes -r requirements.txt
COPY lawdiff/ lawdiff/
COPY national/*.py national/
COPY impact/results.json impact/
COPY national.sqlite .
CMD ["national.lambda_handler.handler"]
