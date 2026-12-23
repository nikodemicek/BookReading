from flask import  Flask, request, render_template, flash, redirect, jsonify
from rq.job import Job
from rq import Queue
from werkzeug.utils import secure_filename

import os
import logging

from app.utils.config import allowed_file
from app.worker import conn
from app.tasks import process_image_task
from app.storage import upload_image

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')


app = Flask(__name__)

app.secret_key =  os.environ.get('FLASK_SECRET_KEY')
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app.config['UPLOAD_FOLDER'] = os.path.join(BASE_DIR, 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16 MB limit

BUCKET_NAME = os.environ.get("BUCKET_NAME")

q = Queue(connection=conn)

@app.route('/', methods=['GET', 'POST'])
def index():

    data = None 

    if request.method == 'POST':

        # handle the uploaded file
        file = request.files.get('file')
        if not file:
            flash('No file part')
            return redirect(request.url)
        
        if allowed_file(file.filename):

            filename = secure_filename(file.filename)

            upload_image(
                file,
                BUCKET_NAME,
                filename,
                content_type=file.mimetype,
            )

            logging.info(f'Processing file {filename} from {BUCKET_NAME}')
            # Enqueue the background job
            job = q.enqueue(f=process_image_task, args=(filename, BUCKET_NAME), result_ttl=5000, job_timeout=600)
            return jsonify({"job_id": job.get_id()}), 202

        else:
            flash('Invalid file type or file too large.')
            return redirect(request.url)
        
    return render_template('index.html', data=data)

@app.route('/results/<job_id>', methods=['GET'])
def get_results(job_id):
    job = Job.fetch(job_id, connection=conn)
    pipeline = job.meta.get("pipeline", {})
    if job.is_finished:
        if isinstance(job.result, dict):
            return jsonify(job.result), 200
        return jsonify({"job_id": job_id, "status": "completed", "matched_books": job.result}), 200
    elif job.is_failed:
        return jsonify({"job_id": job_id, "status": "failed", "error": "Job failed"}), 500
    else:
        return jsonify({
            "job_id": job_id,
            "status": pipeline.get("status", "queued"),
            "stage_history": pipeline.get("stage_history", []),
            "stage_statuses": pipeline.get("stage_statuses", {}),
            "stage_timings": pipeline.get("stage_timings", {}),
            "errors": pipeline.get("errors", []),
        }), 202


if __name__ == '__main__':
    port = int(os.environ.get("PORT", 80))
    app.run(host='0.0.0.0', port=port)
