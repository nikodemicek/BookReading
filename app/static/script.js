$(document).ready(function() {
    $('#upload-form').submit(function(e) {
        e.preventDefault();
        var formData = new FormData(this);
        $('#job-status').text('Uploading image...');
        console.log("upload-form submitted!");
        $.ajax({
            type: 'POST',
            url: '/',
            data: formData,
            contentType: false,
            processData: false,
            success: function(response) {
                // Start polling for status
                console.log("job status checked!");
                checkJobStatus(response.job_id);
            },
            error: function(jqXHR, textStatus, errorThrown) {
                console.log("Error submitting file: " + textStatus + ", " + errorThrown);
                console.log("Response status: " + jqXHR.status + " - " + jqXHR.statusText);
                console.log("Error details:", jqXHR.responseText);
                $('#job-status').text('Error submitting file. ' + textStatus + ", " + errorThrown);
            }
        });
    });
});

function checkJobStatus(jobId) {
    $.ajax({
        type: 'GET',
        url: '/results/' + jobId,
        success: function(response) {
            console.log("job status: ", response.status);
            updateJobStatus(response);
            if (response.status === 'failed') {
                var details = (response.errors || []).join(' ');
                $('#job-status').text(details || 'Processing failed.');
                return;
            }
            if (response.status !== 'completed') {
                // Poll every 2 seconds
                setTimeout(function() { checkJobStatus(jobId); }, 2000);
            } else {
                console.log("Populating the table");
                // Show table container and populate data
                $('#table-container').show();
                populateTable(response.matched_books || response);
            }
        },
        error: function(jqXHR) {
            var message = jqXHR.responseJSON && jqXHR.responseJSON.error;
            $('#job-status').text(message || 'Error checking job status.');
        }
    });
}

function updateJobStatus(response) {
    var labels = {
        queued: 'Your image is queued for processing...',
        downloading: 'Loading your image...',
        detecting: 'Finding books in the image...',
        ocr: 'Reading text from the book spines...',
        matching: 'Identifying likely book titles...',
        enriching: 'Looking up book details...',
        completed: 'Processing complete.',
        failed: 'Processing failed.'
    };
    var message = labels[response.status] || 'Processing your image...';

    if (response.status === 'completed' && response.errors && response.errors.length) {
        message = 'Processing complete with some lookup issues.';
    }
    $('#job-status').text(message);
}

function populateTable(data) {
    var table = $('#table-container table');
    table.html(''); // Clear existing table data
    data = Array.isArray(data) ? data : [];

    // Add table headers
    var headers = '<tr><th>Thumbnail</th><th>Title</th><th>Author</th><th>Description</th><th>Avg Rating</th><th>Ratings count</th></tr>';
    table.append(headers);

    // Add rows
    data.forEach(function(item) {
        var row = '<tr>' +
            '<td><img src="' + item.thumbnail + '" alt="Book Cover"></td>' +
            '<td><b>' + item.title + '</b></td>' +
            '<td>' + item.author + '</td>' +
            '<td>' + item.description + '</td>' +
            '<td>' + item.rating + '</td>' +
            '<td>' + item.rating_count + '</td>' +
            '</tr>';
        table.append(row);
    });
}