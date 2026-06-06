<?php

if ( isset( $_POST['Upload'] ) ) {

    $target_path  = DVWA_WEB_PAGE_TO_ROOT . "hackable/uploads/";
    $target_path .= basename( $_FILES['uploaded']['name'] );

    // PATCH: Only allow image file extensions
    $allowed_extensions = array( "jpg", "jpeg", "png", "gif" );
    $file_extension     = strtolower( pathinfo( $_FILES['uploaded']['name'], PATHINFO_EXTENSION ) );

    // PATCH: Only allow image MIME types
    $allowed_mimetypes = array( "image/jpeg", "image/png", "image/gif" );
    $file_mimetype     = mime_content_type( $_FILES['uploaded']['tmp_name'] );

    if ( !in_array( $file_extension, $allowed_extensions ) ||
         !in_array( $file_mimetype, $allowed_mimetypes ) ) {
        $html .= "<pre>Invalid file type. Only JPG, JPEG, PNG and GIF are allowed.</pre>";
    } else {
        if ( !move_uploaded_file( $_FILES['uploaded']['tmp_name'], $target_path ) ) {
            $html .= '<pre>Your image was not uploaded.</pre>';
        } else {
            $html .= "<pre>{$target_path} succesfully uploaded!</pre>";
        }
    }
}

?>
