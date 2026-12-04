FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY examples ./examples
RUN pip install --no-cache-dir .
ENTRYPOINT ["specgen"]
CMD ["generate", "examples/petstore.json", "--demo-flawed"]
