import os
import boto3
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from flask import Flask, jsonify
from aws_xray_sdk.core import xray_recorder
from aws_xray_sdk.ext.flask.middleware import XRayMiddleware

app = Flask(__name__)

# X-Ray
xray_recorder.configure(service="student-service")
XRayMiddleware(app, xray_recorder)

# Environment variables
REGION = os.environ.get("AWS_REGION", "ap-south-2")
COURSE_URL = os.environ.get("COURSE_SERVICE_URL", "http://k8s-cloudstu-ingressc-54794dc07b-1199954513.ap-south-2.elb.amazonaws.com/courses")

# DynamoDB connection
dynamodb = boto3.resource("dynamodb", region_name=REGION)
students_table = dynamodb.Table("krishna-student")

# HTTP retry session
session = requests.Session()
retry = Retry(
    total=3,
    backoff_factor=0.3,
    status_forcelist=[502, 503, 504]
)
session.mount("http://", HTTPAdapter(max_retries=retry))


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "ok",
        "service": "student-service"
    }), 200


@app.route("/students/<student_id>", methods=["GET"])
def get_student(student_id):
    response = students_table.get_item(
        Key={
            "id": student_id
        }
    )

    item = response.get("Item")

    if not item:
        return jsonify({
            "error": "Student not found"
        }), 404

    # Fetch course details
    course_code = item.get("course")

    if course_code:
        try:
            r = session.get(
                f"{COURSE_URL}/courses/{course_code}",
                timeout=2
            )

            if r.ok:
                item["course"] = r.json()
            else:
                item["course"] = {
                    "code": course_code
                }

        except requests.RequestException:
            item["course"] = {
                "code": course_code
            }

    return jsonify(item), 200


@app.route("/students", methods=["GET"])
def list_students():
    response = students_table.scan()

    return jsonify(
        response.get("Items", [])
    ), 200


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=3000,
        debug=False
    )