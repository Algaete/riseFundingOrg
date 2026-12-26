using System.Net;

namespace FundingPlatform.Infrastructure.Identity.Email;

internal sealed class IdentityEmailTemplate
{
    public string Subject { get; }
    public string PlainText { get; }
    public string Html { get; }

    public static IdentityEmailTemplate Verification(string displayName, string url, int hours) =>
        new(displayName, new ActionEmail(
            Subject: "Confirma tu cuenta de FundingPlatform",
            Heading: "Confirma tu correo",
            Description: "Para activar tu cuenta, abre el enlace y pulsa «Verificar mi correo». Después podrás iniciar sesión y registrar tu ONG.",
            ActionLabel: "Confirmar mi cuenta",
            Url: url,
            Lifetime: hours == 1 ? "1 hora" : $"{hours} horas",
            SafetyNote: "Si no creaste esta cuenta, ignora el mensaje. Tu correo quedará sin confirmar."));

    public static IdentityEmailTemplate PasswordReset(string displayName, string url, int minutes) =>
        new(displayName, new ActionEmail(
            Subject: "Restablece tu contraseña de FundingPlatform",
            Heading: "Restablece tu contraseña",
            Description: "Recibimos una solicitud para cambiar tu contraseña. Abre el enlace y elige una nueva para volver a ingresar.",
            ActionLabel: "Crear nueva contraseña",
            Url: url,
            Lifetime: $"{minutes} minutos",
            SafetyNote: "Si no pediste este cambio, ignora el mensaje. Tu contraseña seguirá siendo la misma."));

    private IdentityEmailTemplate(string displayName, ActionEmail action)
    {
        Subject = action.Subject;
        Html = BuildHtml(displayName, action);
        PlainText = $"""
            FundingPlatform
            {action.Heading}

            Hola, {displayName}.
            {action.Description}

            {action.ActionLabel}
            {action.Url}

            {action.Validity}
            {action.SafetyNote}
            """;
    }

    private sealed record ActionEmail(
        string Subject,
        string Heading,
        string Description,
        string ActionLabel,
        string Url,
        string Lifetime,
        string SafetyNote)
    {
        public string Validity => $"Enlace de un solo uso. Válido durante {Lifetime}.";
    }

    private static string BuildHtml(string displayName, ActionEmail action)
    {
        var url = WebUtility.HtmlEncode(action.Url);
        return $$"""
            <!doctype html>
            <html lang="es">
              <head>
                <meta charset="utf-8">
                <meta name="viewport" content="width=device-width, initial-scale=1">
                <title>{{WebUtility.HtmlEncode(action.Subject)}}</title>
              </head>
              <body style="margin:0;padding:0;background:#eff6f4;font-family:Arial,Helvetica,sans-serif;color:#14362f">
                <div style="display:none;max-height:0;overflow:hidden;mso-hide:all">{{WebUtility.HtmlEncode(action.Validity)}} No compartas este enlace.</div>
                <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" bgcolor="#eff6f4">
                  <tr><td align="center" style="padding:28px 12px">
                    <!--[if mso]><table role="presentation" width="560" cellpadding="0" cellspacing="0"><tr><td><![endif]-->
                    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" bgcolor="#ffffff"
                      style="max-width:560px;border:1px solid #d4e5df;border-radius:18px;table-layout:fixed">
                      <tr>
                        <td bgcolor="#084e41" style="border-radius:17px 17px 0 0;padding:21px 6%;color:#ffffff;font-size:21px;line-height:28px;font-weight:bold;letter-spacing:-0.6px">Funding<span style="color:#98f0d4">Platform</span></td>
                      </tr>
                      <tr><td style="padding:30px 6% 26px">
                        <h1 style="margin:0 0 18px;color:#122f29;font-size:27px;line-height:33px;letter-spacing:-0.7px">{{WebUtility.HtmlEncode(action.Heading)}}</h1>
                        <p style="margin:0 0 8px;color:#1b3932;font-size:16px;line-height:24px;word-break:break-word;overflow-wrap:anywhere">Hola, {{WebUtility.HtmlEncode(displayName)}}.</p>
                        <p style="margin:0 0 22px;color:#36544d;font-size:16px;line-height:25px">{{WebUtility.HtmlEncode(action.Description)}}</p>
                        <table role="presentation" border="0" cellspacing="0" cellpadding="0">
                          <tr><td bgcolor="#06745f" align="center" style="border-radius:9px;mso-padding-alt:14px 18px">
                            <a href="{{url}}" style="display:inline-block;padding:14px 18px;color:#ffffff;font-size:16px;line-height:21px;font-weight:bold;text-decoration:none">{{WebUtility.HtmlEncode(action.ActionLabel)}}</a>
                          </td></tr>
                        </table>
                        <p style="margin:17px 0 0;color:#385850;font-size:14px;line-height:22px">{{WebUtility.HtmlEncode(action.Validity)}}</p>
                        <p style="margin:6px 0 0;color:#385850;font-size:14px;line-height:22px">Si el botón no funciona, <a href="{{url}}" style="color:#006452;text-decoration:underline">abre este enlace</a>.</p>
                      </td></tr>
                      <tr><td bgcolor="#f6faf9" style="border-top:1px solid #dfebe7;border-radius:0 0 17px 17px;padding:18px 6%;color:#435f57;font-size:14px;line-height:21px">
                        {{WebUtility.HtmlEncode(action.SafetyNote)}}
                      </td></tr>
                    </table>
                    <!--[if mso]></td></tr></table><![endif]-->
                  </td></tr>
                </table>
              </body>
            </html>
            """;
    }
}
