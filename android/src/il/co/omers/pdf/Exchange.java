package il.co.omers.pdf;
import android.content.*;
import android.database.*;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.*;
import java.util.UUID;

/** Only ephemeral, randomly named camera targets and explicit share copies. */
public final class Exchange extends ContentProvider {
    static Uri create(Context context,boolean camera)throws IOException{
        String id=UUID.randomUUID()+(camera?".jpg":".pdf");
        File dir=new File(context.getCacheDir(),"exchange");
        dir.mkdirs();
        File f=new File(dir,id);
        if(!f.createNewFile())throw new IOException();
        return Uri.parse("content://il.co.omers.pdf.files/"+id);
    }
    static File file(Context context,Uri uri){
        String s=uri.getLastPathSegment();
        if(s==null||!s.matches("[a-f0-9-]{36}\\.(pdf|jpg)")||uri.getPathSegments().size()!=1)throw new SecurityException();
        return new File(new File(context.getCacheDir(),"exchange"),s);
    }
    public boolean onCreate(){return true;}
    public String getType(Uri u){return file(getContext(),u).getName().endsWith(".jpg")?"image/jpeg":"application/pdf";}
    public ParcelFileDescriptor openFile(Uri u,String mode)throws FileNotFoundException{
        File f=file(getContext(),u);
        if(!f.isFile()||(!mode.equals("r")&&!f.getName().endsWith(".jpg")))throw new FileNotFoundException();
        return ParcelFileDescriptor.open(f,ParcelFileDescriptor.parseMode(mode));
    }
    public Cursor query(Uri uri,String[] fields,String sel,String[] args,String order){
        File f=file(getContext(),uri);
        MatrixCursor c=new MatrixCursor(fields!=null?fields:new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE});
        MatrixCursor.RowBuilder r=c.newRow();
        for(String s:c.getColumnNames())r.add(s.equals(OpenableColumns.DISPLAY_NAME)?"PDFEditorHE"+(getType(uri).equals("image/jpeg")?".jpg":".pdf"):s.equals(OpenableColumns.SIZE)?f.length():null);
        return c;
    }
    public Uri insert(Uri u,ContentValues v){throw new UnsupportedOperationException();}
    public int delete(Uri u,String w,String[] a){throw new UnsupportedOperationException();}
    public int update(Uri u,ContentValues v,String w,String[] a){throw new UnsupportedOperationException();}
}
