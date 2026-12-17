FROM golang:1.25-alpine AS build
WORKDIR /build
COPY solver.go .
RUN CGO_ENABLED=0 GOPROXY=off go build -o /solver solver.go

FROM python:3.12-slim
WORKDIR /app
COPY --from=build /solver .
COPY temporal.py service.py fleet.py planning.py native.py versions.py dashboard.html ./
CMD ["python","-B","service.py"]
