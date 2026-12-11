using System.Globalization;
using System.Text.RegularExpressions;

namespace Backend.Models.Requests;

public static partial class FlyerImportMapper
{
    private static readonly string[] DateFormats = ["yyyy-MM-dd", "yyyy-MM-ddTHH:mm", "yyyy-MM-ddTHH:mm:ss"];

    public static EventRequest ToEventRequest(this FlyerImportRequest flyer)
    {
        var tickets = flyer.Tickets.ToTicketsRequest();

        return new EventRequest
        {
            Name = flyer.Name,
            Type = flyer.Type,
            // Termine ohne vollständiges Datum (z. B. "15.08." ohne Jahr) lassen sich nicht speichern.
            Dates = (flyer.Events ?? [])
                .Where(e => e is not null)
                .Select(e => e!.ToEventDateRequest(tickets))
                .Where(d => d.Start is not null)
                .Select(d => (EventDateRequest?)d)
                .ToList(),
            Artists = (flyer.Artists ?? [])
                .Where(a => !string.IsNullOrWhiteSpace(a?.Name))
                .Select(a => (ArtistRequest?)new ArtistRequest
                {
                    Name = a!.Name,
                    Genres = string.IsNullOrWhiteSpace(a.Genre) ? [] : [a.Genre]
                })
                .ToList(),
            Organizer = flyer.Organizer,
            AgeRestriction = ParseFirstInteger(flyer.AgeRestriction),
            Description = flyer.Description,
            Website = flyer.Website,
            Socials = flyer.Socials,
            ExtraInfo = flyer.ExtraInfo
        };
    }

    private static EventDateRequest ToEventDateRequest(this FlyerEventRequest flyerEvent, TicketsRequest? tickets)
    {
        var start = ParseDate(flyerEvent.Date?.Start);

        return new EventDateRequest
        {
            Start = start,
            End = ParseDate(flyerEvent.Date?.End),
            DoorsOpen = start is not null && TimeOnly.TryParseExact(flyerEvent.Date?.DoorsOpen, "HH:mm", out var doorsOpen)
                ? start.Value.Date.Add(doorsOpen.ToTimeSpan())
                : null,
            Location = flyerEvent.Location,
            // Der Flyer nennt Ticketangaben einmal für alle Termine.
            Tickets = tickets
        };
    }

    private static TicketsRequest? ToTicketsRequest(this FlyerTicketsRequest? tickets)
    {
        var price = ParsePrice(tickets?.Price);
        var hasData = price is not null
            || !string.IsNullOrWhiteSpace(tickets?.Currency)
            || !string.IsNullOrWhiteSpace(tickets?.Url)
            || tickets?.Presale == true;
        if (!hasData) return null;

        return new TicketsRequest
        {
            Price = price,
            Currency = tickets!.Currency,
            Presale = tickets.Presale,
            Url = tickets.Url
        };
    }

    private static DateTime? ParseDate(string? value)
    {
        return DateTime.TryParseExact(value?.Trim(), DateFormats, CultureInfo.InvariantCulture, DateTimeStyles.None, out var parsed)
            ? parsed
            : null;
    }

    // "£15", "29,90 €", "ab 20 EUR" -> erster Betrag
    private static double? ParsePrice(string? value)
    {
        var match = value is null ? null : PriceRegex().Match(value);
        if (match is null || !match.Success) return null;

        return double.Parse(match.Value.Replace(',', '.'), CultureInfo.InvariantCulture);
    }

    // "Ab 16 Jahren", "18+" -> erste Zahl
    private static int? ParseFirstInteger(string? value)
    {
        var match = value is null ? null : IntegerRegex().Match(value);
        return match is not null && match.Success ? int.Parse(match.Value, CultureInfo.InvariantCulture) : null;
    }

    [GeneratedRegex(@"\d+(?:[.,]\d{1,2})?")]
    private static partial Regex PriceRegex();

    [GeneratedRegex(@"\d{1,3}")]
    private static partial Regex IntegerRegex();
}
