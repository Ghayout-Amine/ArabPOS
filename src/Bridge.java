import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import net.oujda_nlp_team.AlKhalil2Analyzer;
class Bridge {
    public static void main(String[] args) throws Exception {
        // Charger une seule instance pour toutes les requêtes Python.
        var analyzer = AlKhalil2Analyzer.getInstance();
        // Conserver les caractères arabes en UTF-8 dans les deux sens.
        var input = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        var output = new PrintWriter(new OutputStreamWriter(System.out, StandardCharsets.UTF_8),true);
        String word;
        while ((word=input.readLine())!=null) {
            // Supprimer les analyses identiques en conservant leur ordre.
            var rows=new LinkedHashSet<String>();
            for (var r : analyzer.processToken(word).getAllResults()) {
                // Isoler la classe et le sous-type morphologiques.
                String[] fields=r.getPartOfSpeech().split("[|]",-1);
                // Transmettre le radical, la catégorie et les clitiques dans des colonnes séparées.
                rows.add(String.join("\t","ROW",r.getStem(),fields[0],fields.length>1?fields[1]:"",r.getProcliticNoDec(),r.getEncliticNoDec()));
            }
            for (var row:rows) output.println(row);
            // Terminer la réponse même si le mot ne possède aucune analyse.
            output.println("END");
        }
    }
}
