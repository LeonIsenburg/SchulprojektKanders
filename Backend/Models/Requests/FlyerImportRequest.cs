namespace Backend.Models.Requests;

// Format des OllamaFlyerAnalyser (POST /api/forward), siehe OllamaFlyerAnalyser/analysis.schema.json.
public class FlyerImportRequest
{
    public string? Name {get; set;}

    public string? Type {get; set;}

    public List<FlyerEventRequest?>? Events {get; set;}

    public List<FlyerArtistRequest?>? Artists {get; set;}

    public FlyerTicketsRequest? Tickets {get; set;}

    public OrganizerRequest? Organizer {get; set;}

    public string? AgeRestriction {get; set;}

    public string? Description {get; set;}

    public string? Website {get; set;}

    public SocialsRequest? Socials {get; set;}

    public List<string?>? ExtraInfo {get; set;}
}

public class FlyerEventRequest
{
    public FlyerDateRequest? Date {get; set;}

    public LocationRequest? Location {get; set;}
}

public class FlyerDateRequest
{
    public string? Start {get; set;}

    public string? End {get; set;}

    public string? DoorsOpen {get; set;}
}

public class FlyerArtistRequest
{
    public string? Name {get; set;}

    public string? Genre {get; set;}
}

public class FlyerTicketsRequest
{
    public string? Price {get; set;}

    public string? Currency {get; set;}

    public bool? Presale {get; set;}

    public string? Url {get; set;}
}
